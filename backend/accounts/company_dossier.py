"""Private, versioned KYB intake."""
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods, require_POST
from .models import Company, CompanyAgent, CompanyDossier, User
from .views import data, error, field, phone_number
from .notifications import notify, notify_admins
from .admin_operations import authorized, audit, change

# No identity document numbers, files, banking secrets or account credentials here.
FIELDS = {
    "legal_name": (150, True),
    "trade_name": (150, True),
    "legal_form": (100, True),
    "rccm": (100, True),
    "nif": (100, True),
    "transport_authorization": (100, True),
    "country": (100, True),
    "region": (100, True),
    "city": (100, True),
    "commune": (100, True),
    "district": (100, True),
    "address": (250, True),
    "main_station": (150, True),
    "business_phone": (30, True),
    "business_email": (254, False),
    "representative_name": (150, True),
    "representative_function": (100, True),
    "secondary_stations": (500, False),
    "website": (250, False),
}


def serialize(company, dossier=None):
    from .company_documents import metadata, REQUIRED, complete
    if dossier is None:
        dossier = CompanyDossier.objects.filter(company=company).first()
    defaults = {
        "trade_name": company.name, "rccm": company.registration_number,
        "country": "Mali", "city": company.city, "address": company.address,
        "representative_name": company.owner.get_full_name(),
    }
    values = {key: defaults.get(key, "") for key in FIELDS}
    if dossier:
        values.update({key: dossier.details.get(key, "") for key in FIELDS})
    return {
        "status": dossier.status if dossier else "DRAFT",
        "revision": dossier.revision if dossier else 0,
        "details": values,
        "correction_reason": dossier.correction_reason if dossier else "",
        "submitted_at": dossier.submitted_at.isoformat() if dossier and dossier.submitted_at else None,
        "company_status": company.status,
        "documents": metadata(dossier),
        "required_documents": list(REQUIRED),
        "documents_complete": complete(dossier),
    }


def validated_details(values, submitting):
    if not isinstance(values, dict) or set(values) - set(FIELDS):
        raise ValueError("Champs du dossier invalides.")
    clean = {}
    for key, (limit, required) in FIELDS.items():
        value = field(values, key, limit, submitting and required)
        if any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
            raise ValueError("Caractères invalides : " + key)
        clean[key] = value
    if clean["business_phone"]:
        clean["business_phone"] = phone_number(clean["business_phone"])
    if clean["business_email"]:
        validate_email(clean["business_email"])
        clean["business_email"] = clean["business_email"].lower()
    if clean["country"] and clean["country"].casefold() != "mali":
        raise ValueError("Cette version est réservée aux compagnies établies au Mali.")
    clean["country"] = "Mali"
    return clean


@never_cache
@csrf_protect
@require_http_methods(["GET", "POST"])
def owner_dossier(request):
    user = request.user
    if not user.is_authenticated:
        return error("Connexion requise.", 401)
    if not user.is_active or user.is_superuser or user.role != User.Role.COMPANY or CompanyAgent.objects.filter(user=user).exists():
        return error("Accès réservé au responsable.", 403)
    with transaction.atomic():
        company = Company.objects.select_for_update().filter(owner=user).first()
        if company is None:
            return error("Accès réservé au responsable.", 403)
        dossier = CompanyDossier.objects.filter(company=company).first()
        if request.method == "GET":
            return JsonResponse(serialize(company, dossier))
        if company.status in (Company.Status.REJECTED, Company.Status.SUSPENDED):
            return error("Contactez l’assistance pour rouvrir le dossier.", 409)
        if dossier and dossier.status not in ("DRAFT", "CORRECTION"):
            return error("Le dossier est verrouillé pendant la vérification.", 409)
        try:
            values = data(request)
            if set(values) != {"action", "revision", "details"} or values["action"] not in ("save", "submit"):
                raise ValueError("Action du dossier invalide.")
            if type(values["revision"]) is not int or values["revision"] != (dossier.revision if dossier else 0):
                return error("Le dossier a changé. Actualisez-le.", 409)
            submitting = values["action"] == "submit"
            clean = validated_details(values["details"], submitting)
        except (ValueError, ValidationError) as exc:
            return error(str(exc))
        if submitting:
            from .company_documents import complete
            if not complete(dossier):
                return error("Déposez tous les justificatifs obligatoires avant la soumission.", 409)
        if dossier is None:
            dossier = CompanyDossier(company=company)
        dossier.details = clean
        dossier.revision += 1
        if submitting:
            dossier.status = CompanyDossier.Status.SUBMITTED
            dossier.submitted_at = timezone.now()
            dossier.correction_reason = ""
        dossier.save()
        if submitting:
            notify_admins("COMPANY_REVIEW", "Dossier compagnie soumis",
                          "Un dossier administratif attend votre examen dans la supervision.")
        return JsonResponse(serialize(company, dossier))


@never_cache
@csrf_protect
@require_POST
@authorized
def request_correction(request, pk):
    with transaction.atomic():
        company = Company.objects.select_for_update().filter(pk=pk).first()
        if company is None:
            return error("Compagnie introuvable.", 404)
        dossier = CompanyDossier.objects.filter(company=company).first()
        values, reason = change(request, {"revision"})
        if not dossier or dossier.status not in ("SUBMITTED", "VERIFIED") or type(values["revision"]) is not int or values["revision"] != dossier.revision:
            return error("Dossier non soumis ou modifié. Actualisez la fiche.", 409)
        if company.status not in (Company.Status.PENDING, Company.Status.VERIFIED):
            return error("Compagnie indisponible.", 409)
        previous = "KYB_" + dossier.status
        dossier.status = CompanyDossier.Status.CORRECTION
        dossier.correction_reason = reason
        dossier.revision += 1
        dossier.save()
        audit(request, "COMPANY", company, previous, "KYB_CORRECTION", reason)
        notify(company.owner_id, "COMPANY_REVIEW", "Dossier à compléter",
               "Consultez votre dossier administratif pour connaître les corrections demandées.")
        return JsonResponse(serialize(company, dossier))
