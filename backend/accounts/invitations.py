"""MFA-protected assisted registration and single-use activation."""
import hashlib
import secrets
import uuid
from datetime import timedelta
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_POST
from .models import AccountInvitation, Company, CompanyDossier, User
from .admin_operations import authorized, audit, change
from .company_dossier import validated_details
from .views import data, error, field, limited, phone_number


def digest(token):
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def issue(user, actor):
    token = secrets.token_urlsafe(32)
    expires = timezone.now() + timedelta(hours=24)
    AccountInvitation.objects.update_or_create(user=user, defaults={
        "token_digest": digest(token), "expires_at": expires,
        "consumed_at": None, "issued_by": actor,
    })
    return {"code": token, "expires_at": expires.isoformat()}


@never_cache
@csrf_protect
@require_POST
@authorized
def create(request):
    if limited(request, "admin-invite-create", 30):
        return error("Trop de demandes. Réessayez plus tard.", 429)
    try:
        v, reason = change(request, {"role", "first_name", "last_name", "phone", "email", "details"})
        role = v["role"]
        if role not in User.Role.values:
            raise ValueError("Type de compte invalide.")
        phone = phone_number(field(v, "phone", 30))
        email = field(v, "email", 254, False).lower()
        if email:
            validate_email(email)
        user = User(username=uuid.uuid4().hex, role=role,
                    first_name=field(v, "first_name", 150), last_name=field(v, "last_name", 150),
                    phone=phone, email=email, is_active=False)
        details = None
        if role == User.Role.COMPANY:
            details = validated_details(v["details"], True)
        elif v["details"] != {}:
            raise ValueError("Les voyageurs ne nécessitent pas de dossier entreprise.")
        with transaction.atomic():
            user.set_unusable_password()
            user.save()
            target = user
            if details is not None:
                target = Company.objects.create(owner=user, name=details["trade_name"],
                    city=details["city"], address=details["address"], registration_number=details["rccm"])
                CompanyDossier.objects.create(company=target, details=details, revision=1)
            invitation = issue(user, request.user)
            audit(request, role, target, "NONE", "INVITED", reason)
            return JsonResponse({"id": target.pk, **invitation}, status=201)
    except ValidationError as exc:
        return error(" ".join(exc.messages))
    except IntegrityError:
        return error("Téléphone ou email déjà utilisé.", 409)


@never_cache
@csrf_protect
@require_POST
@authorized
def reissue(request):
    if limited(request, "admin-invite-reissue", 30):
        return error("Trop de demandes. Réessayez plus tard.", 429)
    v, reason = change(request, {"phone", "role"})
    phone = phone_number(field(v, "phone", 30))
    if v["role"] not in User.Role.values:
        raise ValueError("Type de compte invalide.")
    with transaction.atomic():
        user = User.objects.select_for_update().filter(phone=phone, role=v["role"], is_active=False,
                    is_superuser=False, is_staff=False).first()
        if not user or user.has_usable_password():
            return error("Aucune invitation réémissible.", 409)
        old = AccountInvitation.objects.filter(user=user, consumed_at__isnull=True).first()
        if not old:
            return error("Aucune invitation réémissible.", 409)
        target = user
        if user.role == User.Role.COMPANY:
            target = Company.objects.filter(owner=user, status=Company.Status.PENDING).first()
            if not target:
                return error("Compagnie indisponible.", 409)
        invitation = issue(user, request.user)
        audit(request, user.role, target, "INVITED", "REINVITED", reason)
        return JsonResponse({"id": target.pk, **invitation})


@never_cache
@csrf_protect
@require_POST
def activate(request):
    if request.user.is_authenticated:
        return error("Déconnectez-vous avant d'activer votre compte.", 409)
    if limited(request, "invitation-activate", 15):
        return error("Trop de tentatives. Réessayez plus tard.", 429)
    invalid = "Invitation invalide, expirée ou déjà utilisée."
    try:
        v = data(request)
        if set(v) != {"code", "password", "password_confirmation", "terms"}:
            raise ValueError("Données invalides.")
        code = field(v, "code", 43)
        if len(code) != 43 or not code.isascii():
            return error(invalid, 400)
        password = v["password"]
        if not isinstance(password, str) or not 8 <= len(password) <= 128 or password != v["password_confirmation"]:
            raise ValueError("Mot de passe invalide ou confirmation différente.")
        if v["terms"] is not True:
            raise ValueError("Acceptez les conditions d'utilisation.")
        token_digest = digest(code)
        with transaction.atomic():
            user_id = AccountInvitation.objects.filter(token_digest=token_digest).values_list("user_id", flat=True).first()
            if user_id is None:
                return error(invalid)
            user = User.objects.select_for_update().filter(pk=user_id, is_active=False, is_superuser=False, is_staff=False).first()
            if not user or user.has_usable_password():
                return error(invalid)
            invite = AccountInvitation.objects.select_for_update().filter(user=user, token_digest=token_digest,
                        consumed_at__isnull=True, expires_at__gt=timezone.now()).first()
            if not invite:
                return error(invalid)
            if user.role == User.Role.COMPANY and not Company.objects.filter(owner=user, status=Company.Status.PENDING).exists():
                return error(invalid)
            validate_password(password, user=user)
            user.set_password(password)
            user.is_active = True
            user.session_version += 1
            user.save(update_fields=["password", "is_active", "session_version"])
            invite.consumed_at = timezone.now()
            invite.save(update_fields=["consumed_at"])
            return JsonResponse({"activated": True})
    except ValidationError as exc:
        return error(" ".join(exc.messages))
    except ValueError as exc:
        return error(str(exc))
