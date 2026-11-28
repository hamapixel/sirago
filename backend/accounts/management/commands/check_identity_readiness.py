"""Read-only identity readiness gate; does not certify external controls."""
import os
from cryptography.fernet import InvalidToken
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db.models import Prefetch
from accounts.models import AdminMFA, AgentDocument, Company, CompanyAgent, CompanyDocument
from accounts.company_documents import cipher, decrypt, REQUIRED
from accounts.agent_review import decrypt as decrypt_agent, KINDS


class Command(BaseCommand):
    help = "Check production identity settings and outstanding verification records."

    def handle(self, *args, **options):
        problems = []
        if os.environ.get("SIRAGO_ENV") != "production" or settings.DEBUG:
            problems.append("Le profil Django de production doit être actif.")
        if not all(getattr(settings, flag, False) for flag in (
                "SIRAGO_ADMIN_MFA_REQUIRED", "SIRAGO_COMPANY_MFA_REQUIRED", "SIRAGO_AGENT_REVIEW_REQUIRED")):
            problems.append("Les trois contrôles d'accès de production doivent être obligatoires.")
        key_ok = bool(os.environ.get("SIRAGO_KYB_KEY"))
        if key_ok:
            try:
                cipher()
            except (ValueError, UnicodeError):
                key_ok = False
        if not key_ok:
            problems.append("Une clé documentaire Fernet dédiée et valide est requise.")
        companies = Company.objects.filter(status=Company.Status.VERIFIED)
        missing = 0
        for company in companies.prefetch_related(Prefetch("dossier__documents", queryset=CompanyDocument.objects.defer("encrypted_content"))).iterator(chunk_size=100):
            dossier = getattr(company, "dossier", None)
            if not dossier or dossier.status != "VERIFIED" or not set(REQUIRED).issubset(d.kind for d in dossier.documents.all()):
                missing += 1
        if missing:
            problems.append(f"Compagnies actives avec dossier non régularisé : {missing}.")
        owners = companies.exclude(owner_id__in=AdminMFA.objects.filter(enabled=True).values("user_id")).count()
        if owners:
            problems.append(f"Responsables de compagnies actives sans MFA : {owners}.")
        agents = 0
        for agent in CompanyAgent.objects.filter(company__status=Company.Status.VERIFIED,user__is_active=True).prefetch_related(Prefetch("identity_documents", queryset=AgentDocument.objects.defer("encrypted_content"))).iterator(chunk_size=100):
            if (agent.review_status != "VERIFIED" or not agent.access_allowed()
                    or not set(KINDS).issubset(d.kind for d in agent.identity_documents.all())):
                agents += 1
        if agents:
            problems.append(f"Comptes agents actifs à régulariser : {agents}.")
        if key_ok:
            unreadable = 0
            for model, reader in ((CompanyDocument, decrypt), (AgentDocument, decrypt_agent)):
                for doc in model.objects.all().iterator(chunk_size=1):
                    try:
                        reader(doc)
                    except (InvalidToken, ValueError, UnicodeError):
                        unreadable += 1
            if unreadable:
                problems.append(f"Justificatifs indéchiffrables : {unreadable}.")
        if problems:
            for problem in problems:
                self.stderr.write(problem)
            raise CommandError("Contrôle des identités non satisfait. Aucune donnée modifiée.")
        self.stdout.write(self.style.SUCCESS("Contrôles locaux des identités satisfaits."))
        self.stdout.write("Restent à vérifier : HTTPS réel, sauvegardes/restauration, contrôle humain, rétention, antivirus, paiement et tests de charge.")
