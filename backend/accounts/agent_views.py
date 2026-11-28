import uuid
from datetime import date
from django.utils import timezone
from .notifications import notify_admins
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError,transaction
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods,require_POST
from .models import Company,CompanyAgent,User,PushSubscription
from .views import data,error,field,phone_number

def owner_company(request):
    if not request.user.is_authenticated:return None,error("Connexion requise.",401)
    if not request.user.is_active or request.user.is_superuser or request.user.role!=User.Role.COMPANY or CompanyAgent.objects.filter(user=request.user).exists():
        return None,error("Accès réservé au responsable.",403)
    company=Company.objects.select_for_update().filter(owner=request.user,status=Company.Status.VERIFIED).first()
    return (company,None) if company else (None,error("Compagnie vérifiée requise.",403))

def row(a):
    u=a.user
    return {"id":a.pk,"matricule":f"SRG-AG-{a.pk:08d}","first_name":u.first_name,"last_name":u.last_name,"phone":u.phone,"email":u.email,"role":a.role,"active":u.is_active,
            "review_status":a.review_status,"review_revision":a.review_revision,"documents":list(a.identity_documents.order_by("kind").values_list("kind",flat=True)),
            "station_city":a.station_city,"station_name":a.station_name,"hired_on":a.hired_on.isoformat() if a.hired_on else None,
            "identity_checked_at":a.identity_checked_at.isoformat() if a.identity_checked_at else None,
            "identity_checked_by":a.identity_checked_by.get_full_name() or a.identity_checked_by.username if a.identity_checked_by else None,
            "created_at":a.created_at.isoformat(),"last_login":u.last_login.isoformat() if u.last_login else None}

def professional_details(company, values, actor):
    city=field(values,"station_city",100)
    station=field(values,"station_name",200)
    if not company.routes.filter(origin=city,boarding_point=station,active=True).exists():
        raise ValueError("Choisissez une gare de départ active de votre compagnie.")
    hired=date.fromisoformat(field(values,"hired_on",10))
    if hired>timezone.localdate():
        raise ValueError("La date de recrutement ne peut pas être future.")
    if values.get("identity_checked") is not True:
        raise ValueError("Le responsable doit confirmer avoir contrôlé l'identité de l'agent.")
    return dict(station_city=city,station_name=station,hired_on=hired,
                identity_checked_at=timezone.now(),identity_checked_by=actor)

def set_password(user,values):
    password=values.get("password")
    if not isinstance(password,str) or not 8<=len(password)<=128 or password!=values.get("password_confirmation"):
        raise ValueError("Mot de passe invalide ou confirmation différente (8 à 128 caractères).")
    validate_password(password,user=user)
    user.set_password(password)

@never_cache
@csrf_protect
@require_http_methods(["GET","POST"])
def agents(request):
    try:
        with transaction.atomic():
            c,denied=owner_company(request)
            if denied is not None:return denied
            if request.method=="GET":
                return JsonResponse({"items":[row(a) for a in c.agents.select_related("user","identity_checked_by").order_by("id")],
                                     "stations":[{"city":city,"name":name} for city,name in c.routes.filter(active=True).order_by("origin","boarding_point").values_list("origin","boarding_point").distinct()]})
            if c.agents.count()>=100:return error("Limite de 100 comptes agents atteinte.",409)
            v=data(request)
            details=professional_details(c,v,request.user)
            role=v.get("role")
            if role not in CompanyAgent.Role.values:raise ValueError("Rôle invalide.")
            email=field(v,"email",254,False).lower()
            if email:validate_email(email)
            u=User(username=uuid.uuid4().hex,role=User.Role.COMPANY,first_name=field(v,"first_name",150),last_name=field(v,"last_name",150),phone=phone_number(field(v,"phone",30)),email=email)
            set_password(u,v)
            u.save()
            a=CompanyAgent.objects.create(user=u,company=c,role=role,review_status="PENDING",**details)
            from .admin_operations import audit
            audit(request,"AGENT",a,"NONE","PENDING","Création du compte agent")
            notify_admins("COMPANY_REVIEW","Nouvel agent déclaré","Une compagnie a déclaré un agent. Consultez sa fiche dans la supervision.")
            return JsonResponse(row(a),status=201)
    except ValidationError as exc:return error(" ".join(exc.messages))
    except ValueError as exc:return error(str(exc))
    except IntegrityError:return error("Téléphone ou email déjà utilisé.",409)

@never_cache
@csrf_protect
@require_POST
def agent_update(request,pk):
    try:
        with transaction.atomic():
            c,denied=owner_company(request)
            if denied is not None:return denied
            if not 1<=pk<=2**63-1:return error("Agent introuvable.",404)
            a=c.agents.select_for_update().filter(pk=pk).first()
            if not a:return error("Agent introuvable.",404)
            u=User.objects.select_for_update().get(pk=a.user_id)
            v=data(request)
            action=v.get("action")
            previous=a.review_status
            if a.review_status=="SUSPENDED" and action!="disable":return error("Agent suspendu par SiraGo. Seul le Superadmin peut lever cette suspension.",403)
            if action=="disable":
                u.is_active=False
                u.set_unusable_password()
                u.session_version+=1
                u.save(update_fields=["is_active","password","session_version"])
                PushSubscription.objects.filter(recipient=u).delete()
            elif action in ("enable","reset_password"):
                if action=="reset_password" and not u.is_active:return error("Réactivez cet agent.",409)
                set_password(u,v)
                u.is_active=True
                u.session_version+=1
                u.save(update_fields=["is_active","password","session_version"])
                PushSubscription.objects.filter(recipient=u).delete()
            elif action=="profile":
                if set(v)!={"action","station_city","station_name","hired_on","identity_checked"}:
                    raise ValueError("Champs de la fiche invalides.")
                details=professional_details(c,v,request.user)
                for key,value in details.items():setattr(a,key,value)
                a.review_status="PENDING"
                a.review_revision+=1
                a.save(update_fields=[*details,"review_status","review_revision"])
                notify_admins("COMPANY_REVIEW","Fiche agent modifiée","Une fiche agent doit être réexaminée.")
            elif action=="role":
                role=v.get("role")
                if role not in CompanyAgent.Role.values:raise ValueError("Rôle invalide.")
                if a.role!=role:
                    a.role=role
                    a.review_status="PENDING"
                    a.review_revision+=1
                    a.save(update_fields=["role","review_status","review_revision"])
                    notify_admins("COMPANY_REVIEW","Rôle agent modifié","Une fiche agent doit être réexaminée.")
            else:raise ValueError("Action invalide.")
            if action in ("profile","role"):
                u.session_version+=1
                u.save(update_fields=["session_version"])
                PushSubscription.objects.filter(recipient=u).delete()
            from .admin_operations import audit
            audit(request,"AGENT",a,previous,a.review_status,{"disable":"Désactivation par le responsable","enable":"Réactivation par le responsable","reset_password":"Réinitialisation du mot de passe","profile":"Modification de la fiche","role":"Modification du rôle"}[action])
            a.user=u
            return JsonResponse(row(a))
    except ValidationError as exc:return error(" ".join(exc.messages))
    except ValueError as exc:return error(str(exc))
