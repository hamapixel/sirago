"""Private document intake and review; never serve uploads from public media."""
import base64
import os
from io import BytesIO
from cryptography.fernet import Fernet, InvalidToken
from PIL import Image, ImageOps
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import HttpResponse, JsonResponse
from django.utils.crypto import salted_hmac
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods, require_GET, require_POST
from .models import Company, CompanyAgent, CompanyDossier, CompanyDocument, User
from .views import error, limited
from .admin_operations import authorized, audit, change
from .notifications import notify

REQUIRED = ("RCCM", "NIF", "TRANSPORT", "ID_FRONT", "ID_BACK", "HEADQUARTERS")
KINDS = REQUIRED + ("MANDATE",)
MAX_BYTES = 2 * 1024 * 1024


def cipher():
    key = os.environ.get("SIRAGO_KYB_KEY")
    if key:
        try:
            return Fernet(key.encode("ascii"))
        except (ValueError, UnicodeError) as exc:
            raise ValueError("Clé documentaire invalide. Contactez l’assistance.") from exc
    if os.environ.get("SIRAGO_ENV") == "production":
        raise ValueError("Stockage documentaire non configuré.")
    derived = salted_hmac("sirago.kyb.documents.v1", "fernet", secret=settings.SECRET_KEY,
                          algorithm="sha256").digest()
    return Fernet(base64.urlsafe_b64encode(derived))


def normalize(upload):
    if upload is None or not 0 < upload.size <= MAX_BYTES:
        raise ValueError("Choisissez un scan de 2 Mo maximum.")
    try:
        with Image.open(BytesIO(upload.read(MAX_BYTES + 1))) as img:
            if img.format not in ("JPEG", "PNG") or getattr(img, "is_animated", False):
                raise ValueError("Seuls JPEG et PNG sont autorisés.")
            if max(img.size) > 4096 or img.width * img.height > 12_000_000:
                raise ValueError("Dimensions du scan trop importantes.")
            img = ImageOps.exif_transpose(img).convert("RGBA")
            clean = Image.new("RGB", img.size, "white")
            clean.paste(img, mask=img.getchannel("A"))
            out = BytesIO()
            clean.save(out, format="JPEG", quality=92, optimize=True)
            if out.tell() > MAX_BYTES:
                raise ValueError("Scan trop volumineux après traitement.")
            return out.getvalue()
    except (OSError, Image.DecompressionBombError, SyntaxError) as exc:
        raise ValueError("Image illisible ou invalide.") from exc


def context(dossier_id, kind):
    return f"kyb:{dossier_id}:{kind}:".encode("ascii")


def encrypt(dossier_id, kind, raw):
    return cipher().encrypt(context(dossier_id, kind) + raw)


def decrypt(doc):
    value = cipher().decrypt(bytes(doc.encrypted_content))
    prefix = context(doc.dossier_id, doc.kind)
    if not value.startswith(prefix):
        raise InvalidToken
    return value[len(prefix):]


def metadata(dossier):
    if not dossier:
        return []
    return [{"kind": kind, "updated_at": updated.isoformat()}
            for kind, updated in dossier.documents.order_by("kind").values_list("kind", "updated_at")]


def complete(dossier):
    return bool(dossier and set(REQUIRED).issubset(dossier.documents.values_list("kind", flat=True)))


def owner(request, lock=False):
    u = request.user
    if not u.is_authenticated:
        return None, error("Connexion requise.", 401)
    if not u.is_active or u.is_superuser or u.role != User.Role.COMPANY or CompanyAgent.objects.filter(user=u).exists():
        return None, error("Accès réservé au responsable.", 403)
    qs = Company.objects.select_for_update() if lock else Company.objects
    company = qs.filter(owner=u).first()
    return (company, None) if company else (None, error("Accès réservé au responsable.", 403))


def download(doc):
    try:
        raw = decrypt(doc)
    except (InvalidToken, ValueError, UnicodeError):
        return error("Document indisponible. Contactez l’assistance.", 503)
    response = HttpResponse(raw, content_type="image/jpeg")
    response["Content-Disposition"] = f'attachment; filename="{doc.kind.lower()}.jpg"'
    response["X-Content-Type-Options"] = "nosniff"
    return response


@never_cache
@csrf_protect
@require_http_methods(["GET", "POST"])
def owner_document(request, kind):
    if kind not in KINDS:
        return error("Type de document invalide.", 404)
    with transaction.atomic():
        company, denied = owner(request, lock=request.method == "POST")
        if denied is not None:
            return denied
        dossier = CompanyDossier.objects.filter(company=company).first()
        if request.method == "GET":
            doc = CompanyDocument.objects.filter(dossier=dossier, kind=kind).first() if dossier else None
            return download(doc) if doc else error("Document introuvable.", 404)
        if not dossier or dossier.status not in ("DRAFT", "CORRECTION") or company.status in ("REJECTED", "SUSPENDED"):
            return error("Enregistrez un brouillon modifiable avant le dépôt.", 409)
        if limited(request, "kyb-upload", 40):
            return error("Trop de dépôts. Réessayez plus tard.", 429)
        if request.POST.getlist("revision") != [str(dossier.revision)]:
            return error("Le dossier a changé. Actualisez-le.", 409)
        if set(request.POST) != {"revision"} or set(request.FILES) != {"file"} or len(request.FILES.getlist("file")) != 1:
            return error("Dépôt invalide.")
        try:
            raw = normalize(request.FILES["file"])
            encrypted = encrypt(dossier.pk, kind, raw)
        except (ValueError, UnicodeError) as exc:
            return error(str(exc))
        CompanyDocument.objects.update_or_create(dossier=dossier, kind=kind, defaults={"encrypted_content": encrypted})
        dossier.revision += 1
        dossier.save(update_fields=["revision", "updated_at"])
        from .company_dossier import serialize
        return JsonResponse(serialize(company, dossier))


@never_cache
@require_GET
@authorized
def admin_document(request, pk, kind):
    if kind not in KINDS:
        return error("Type de document invalide.", 404)
    with transaction.atomic():
        company = Company.objects.select_for_update().filter(pk=pk).first()
        if company is None:
            return error("Compagnie introuvable.", 404)
        doc = CompanyDocument.objects.filter(dossier__company=company, kind=kind).first()
        if doc is None:
            return error("Document introuvable.", 404)
        response = download(doc)
        if response.status_code == 200:
            audit(request, "COMPANY", company, "KYB_DOCUMENT", "KYB_DOC_READ", kind)
        return response


@never_cache
@csrf_protect
@require_POST
@authorized
def approve(request, pk):
    from .company_dossier import serialize, validated_details
    with transaction.atomic():
        company = Company.objects.select_for_update().filter(pk=pk).first()
        if company is None:
            return error("Compagnie introuvable.", 404)
        dossier = CompanyDossier.objects.filter(company=company).first()
        values, reason = change(request, {"revision", "reviewed_documents"})
        if not dossier or dossier.status != "SUBMITTED" or type(values["revision"]) is not int or dossier.revision != values["revision"]:
            return error("Dossier non soumis ou modifié. Actualisez la fiche.", 409)
        if company.status not in ("PENDING", "VERIFIED") or not company.owner.is_active:
            return error("Compagnie ou responsable indisponible.", 409)
        if not complete(dossier):
            return error("Justificatifs obligatoires manquants.", 409)
        docs = list(dossier.documents.all())
        kinds = {doc.kind for doc in docs}
        reviewed = values["reviewed_documents"]
        if not isinstance(reviewed, list) or any(not isinstance(k, str) for k in reviewed) or len(reviewed) != len(kinds) or set(reviewed) != kinds:
            return error("Confirmez l'examen de toutes les pièces déposées.")
        try:
            clean = validated_details(dossier.details, True)
            for doc in docs:
                decrypt(doc)
        except (ValueError, ValidationError, InvalidToken, UnicodeError):
            return error("Dossier ou document invalide. Demandez une correction.", 409)
        previous = company.status
        company.name = clean["trade_name"]
        company.city = clean["city"]
        company.address = clean["address"]
        company.registration_number = clean["rccm"]
        company.status = Company.Status.VERIFIED
        company.save(update_fields=["name", "city", "address", "registration_number", "status"])
        dossier.status = CompanyDossier.Status.VERIFIED
        dossier.correction_reason = ""
        dossier.revision += 1
        dossier.save()
        audit(request, "COMPANY", company, "KYB_SUBMITTED", "KYB_VERIFIED", reason)
        if previous != company.status:
            audit(request, "COMPANY", company, previous, company.status, reason)
        notify(company.owner_id, "COMPANY_REVIEW", "Dossier administratif validé",
               "Votre dossier est vérifié et votre compagnie est validée.")
        return JsonResponse(serialize(company, dossier))
