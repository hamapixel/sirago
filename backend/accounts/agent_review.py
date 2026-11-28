"""Private agent scans and independent supervision review."""
from cryptography.fernet import InvalidToken
from django.db import transaction
from django.http import HttpResponse, JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_GET, require_http_methods, require_POST
from .admin_operations import authorized, audit, change
from .agent_views import owner_company, row
from .company_documents import cipher, normalize
from .models import AgentDocument, Company, CompanyAgent, PushSubscription, User
from .notifications import notify, notify_admins
from .views import error, limited

KINDS = ("ID_FRONT", "ID_BACK")


def prefix(agent_id, kind):
    return f"agent:{agent_id}:{kind}:".encode("ascii")


def decrypt(doc):
    raw = cipher().decrypt(bytes(doc.encrypted_content))
    expected = prefix(doc.agent_id, doc.kind)
    if not raw.startswith(expected):
        raise InvalidToken
    return raw[len(expected):]


def download(doc):
    try:
        raw = decrypt(doc)
    except (InvalidToken, ValueError, UnicodeError):
        return error("Document indisponible.", 503)
    response = HttpResponse(raw, content_type="image/jpeg")
    response["Content-Disposition"] = f'attachment; filename="agent-{doc.kind.lower()}.jpg"'
    response["X-Content-Type-Options"] = "nosniff"
    return response


def revoke(user):
    user.session_version += 1
    user.save(update_fields=["session_version"])
    PushSubscription.objects.filter(recipient=user).delete()


@never_cache
@csrf_protect
@require_http_methods(["GET", "POST"])
def owner_document(request, pk, kind):
    if kind not in KINDS:
        return error("Type de document invalide.", 404)
    with transaction.atomic():
        company, denied = owner_company(request)
        if denied is not None:
            return denied
        agent = company.agents.select_for_update().filter(pk=pk).first()
        if not agent:
            return error("Agent introuvable.", 404)
        if request.method == "GET":
            doc = agent.identity_documents.filter(kind=kind).first()
            return download(doc) if doc else error("Document introuvable.", 404)
        if agent.review_status == "SUSPENDED":
            return error("Agent suspendu par SiraGo.", 403)
        if limited(request, "agent-document-upload", 40):
            return error("Trop de dépôts. Réessayez plus tard.", 429)
        if request.POST.getlist("revision") != [str(agent.review_revision)]:
            return error("Fiche modifiée. Actualisez-la.", 409)
        if set(request.POST) != {"revision"} or set(request.FILES) != {"file"} or len(request.FILES.getlist("file")) != 1:
            return error("Dépôt invalide.")
        try:
            raw = normalize(request.FILES["file"])
            encrypted = cipher().encrypt(prefix(agent.pk, kind) + raw)
        except (ValueError, UnicodeError) as exc:
            return error(str(exc))
        previous = agent.review_status
        AgentDocument.objects.update_or_create(agent=agent, kind=kind, defaults={"encrypted_content": encrypted})
        agent.review_status = "PENDING"
        agent.review_revision += 1
        agent.save(update_fields=["review_status","review_revision"])
        revoke(User.objects.select_for_update().get(pk=agent.user_id))
        audit(request, "AGENT", agent, previous, "AGENT_DOC_UPLOADED", kind)
        if set(agent.identity_documents.values_list("kind", flat=True)) == set(KINDS):
            notify_admins("COMPANY_REVIEW", "Justificatifs agent disponibles", "Une fiche agent attend votre examen dans la supervision.")
        return JsonResponse(row(agent))


@never_cache
@require_GET
@authorized
def admin_document(request, company_pk, pk, kind):
    if kind not in KINDS:
        return error("Type de document invalide.", 404)
    with transaction.atomic():
        company = Company.objects.select_for_update().filter(pk=company_pk).first()
        if not company:
            return error("Compagnie introuvable.", 404)
        agent = company.agents.filter(pk=pk).first()
        doc = agent.identity_documents.filter(kind=kind).first() if agent else None
        if not doc:
            return error("Document introuvable.", 404)
        response = download(doc)
        if response.status_code == 200:
            audit(request, "AGENT", agent, "AGENT_DOCUMENT", "AGENT_DOC_READ", kind)
        return response


@never_cache
@csrf_protect
@require_POST
@authorized
def review(request, company_pk, pk):
    values, reason = change(request, {"action", "revision", "reviewed_documents"})
    action = values["action"]
    if action not in ("approve", "suspend", "reopen") or type(values["revision"]) is not int:
        return error("Action invalide.")
    with transaction.atomic():
        company = Company.objects.select_for_update().filter(pk=company_pk).first()
        if not company:
            return error("Compagnie introuvable.", 404)
        agent = company.agents.select_for_update().filter(pk=pk).first()
        if not agent:
            return error("Agent introuvable.", 404)
        if agent.review_revision != values["revision"]:
            return error("Fiche modifiée. Actualisez-la.", 409)
        user = User.objects.select_for_update().get(pk=agent.user_id)
        previous = agent.review_status
        if action == "approve":
            if previous == "VERIFIED" or company.status != Company.Status.VERIFIED:
                return error("Vérification indisponible.", 409)
            if not (agent.station_city and agent.station_name and agent.hired_on and agent.identity_checked_at and agent.identity_checked_by_id
                    and company.routes.filter(origin=agent.station_city,boarding_point=agent.station_name,active=True).exists()):
                return error("Fiche professionnelle et gare active obligatoires.", 409)
            reviewed = values["reviewed_documents"]
            docs = list(agent.identity_documents.all())
            if (not isinstance(reviewed, list) or any(not isinstance(x,str) for x in reviewed)
                    or len(reviewed)!=len(KINDS) or set(reviewed)!=set(KINDS)
                    or {d.kind for d in docs}!=set(KINDS)):
                return error("Examinez le recto et le verso de la pièce d'identité.", 409)
            try:
                for doc in docs:
                    decrypt(doc)
            except (InvalidToken, ValueError, UnicodeError):
                return error("Justificatif indisponible.", 409)
            agent.review_status = "VERIFIED"
        elif action == "reopen":
            if previous != "SUSPENDED" or values["reviewed_documents"] != []:
                return error("Réouverture indisponible.", 409)
            agent.review_status = "PENDING"
        else:
            if previous == "SUSPENDED" or values["reviewed_documents"] != []:
                return error("Suspension indisponible.", 409)
            agent.review_status = "SUSPENDED"
        agent.review_revision += 1
        agent.save(update_fields=["review_status","review_revision"])
        revoke(user)
        audit(request, "AGENT", agent, previous, agent.review_status, reason)
        notify(company.owner_id, "COMPANY_REVIEW", "Décision administrative sur un agent",
               "Consultez la fiche agent dans votre espace compagnie.")
        agent.user = user
        return JsonResponse(row(agent))
