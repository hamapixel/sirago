"""Superadmin-authorized, out-of-band owner MFA enrollment and recovery."""
import secrets
import uuid
from datetime import timedelta
from django.db import transaction
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_POST
from .admin_operations import authorized, audit, change
from .mfa import digest, event, owner_account
from .models import AdminMFA, Company, PushSubscription, User
from .views import error, limited


@never_cache
@csrf_protect
@require_POST
@authorized
def issue(request, pk):
    if limited(request, "company-mfa-issue", 20):
        return error("Trop de demandes. Réessayez plus tard.", 429)
    values, reason = change(request, {"reset", "expected_enabled"})
    if type(values["reset"]) is not bool or type(values["expected_enabled"]) is not bool:
        return error("Action invalide.")
    with transaction.atomic():
        company = Company.objects.filter(pk=pk).first()
        if not company or company.status in ("REJECTED", "SUSPENDED"):
            return error("Compagnie indisponible.", 409)
        user = User.objects.select_for_update().filter(pk=company.owner_id, is_active=True).first()
        if not user or not owner_account(user) or not user.has_usable_password():
            return error("Responsable actif requis.", 409)
        state, _ = AdminMFA.objects.get_or_create(user=user)
        if state.enabled != values["expected_enabled"] or state.enabled != values["reset"]:
            return error("État de sécurité modifié. Actualisez la fiche.", 409)
        token = secrets.token_hex(24)
        state.enabled = False
        state.encrypted_secret = ""
        state.recovery_hashes = []
        state.last_step = -1
        state.version = uuid.uuid4()
        state.enrollment_hash = digest(token)
        state.enrollment_expires = timezone.now() + timedelta(minutes=15)
        state.save()
        user.session_version += 1
        user.save(update_fields=["session_version"])
        PushSubscription.objects.filter(recipient=user).delete()
        event(user, "OPERATOR_RESET" if values["reset"] else "ACTIVATION_ISSUED")
        audit(request, "COMPANY", company, "MFA_ENABLED" if values["reset"] else "MFA_PENDING",
              "MFA_RESET" if values["reset"] else "MFA_ISSUED", reason)
        return JsonResponse({"code": token, "expires_at": state.enrollment_expires.isoformat()})
