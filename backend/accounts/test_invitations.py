from datetime import timedelta
from django.core.cache import cache
from django.test import Client, TestCase, override_settings
from django.utils import timezone
from .company_dossier import FIELDS
from .models import AccountInvitation, AdminAction, Company, CompanyDossier, User
from .test_helpers import force_mfa_login


@override_settings(SIRAGO_ADMIN_MFA_REQUIRED=True)
class InvitationTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.admin = User.objects.create_superuser(username="invite-admin")
        force_mfa_login(self.client, self.admin)
        self.create_url = "/api/v1/auth/supervision/invitations/create/"
        self.reissue_url = "/api/v1/auth/supervision/invitations/reissue/"
        self.activate_url = "/api/v1/auth/invitation/activate/"
        self.person = {"role": "TRAVELER", "first_name": "Awa", "last_name": "Test",
                       "phone": "70000002", "email": "", "details": {},
                       "reason": "Demande du titulaire", "confirm": True}
        self.password = "Fleuve!Nouveau2026"
        self.guest = Client()

    def post(self, client, url, body):
        return client.post(url, body, content_type="application/json")

    def invite(self, **overrides):
        response = self.post(self.client, self.create_url, {**self.person, **overrides})
        self.assertEqual(response.status_code, 201, response.content)
        return response.json()

    def activate(self, code, **overrides):
        return self.post(self.guest, self.activate_url, {
            "code": code, "password": self.password, "password_confirmation": self.password,
            "terms": True, **overrides})

    def test_traveler_activation_single_use(self):
        invitation = self.invite()
        user = User.objects.get(pk=invitation["id"])
        self.assertFalse(user.is_active)
        self.assertFalse(user.has_usable_password())
        row = AccountInvitation.objects.get(user=user)
        self.assertNotEqual(row.token_digest, invitation["code"])
        self.assertEqual(len(row.token_digest), 64)
        self.assertTrue(AdminAction.objects.filter(target_type="TRAVELER", target_id=user.pk, after="INVITED").exists())
        self.assertEqual(self.activate(invitation["code"], terms=False).status_code, 400)
        self.assertEqual(self.activate(invitation["code"]).status_code, 200)
        self.assertEqual(self.activate(invitation["code"]).status_code, 400)
        user.refresh_from_db()
        row.refresh_from_db()
        self.assertTrue(user.is_active)
        self.assertTrue(user.check_password(self.password))
        self.assertIsNotNone(row.consumed_at)
        login = self.post(self.guest, "/api/v1/auth/login/", {"identifier": "70000002", "password": self.password})
        self.assertEqual(login.status_code, 200, login.content)
        self.assertEqual(login.json()["role"], "TRAVELER")

    def test_company_requires_complete_text_dossier_and_remains_pending(self):
        self.assertEqual(self.post(self.client, self.create_url, {**self.person, "role": "COMPANY"}).status_code, 400)
        details = {key: "Exemple" for key in FIELDS}
        details.update(country="Mali", city="Bamako", trade_name="Transport Demo",
                       business_phone="70000003", business_email="demo@example.com")
        inv = self.invite(role="COMPANY", details=details)
        company = Company.objects.get(pk=inv["id"])
        dossier = CompanyDossier.objects.get(company=company)
        self.assertEqual(dossier.status, "DRAFT")
        self.assertEqual(dossier.details["trade_name"], company.name)
        self.assertEqual(self.activate(inv["code"]).status_code, 200)
        company.refresh_from_db()
        self.assertEqual(company.status, "PENDING")
        self.assertFalse(dossier.documents.exists())
        self.assertEqual(self.post(self.guest, "/api/v1/auth/login/", {"identifier": "70000002", "password": self.password}).status_code, 200)
        self.assertEqual(self.guest.get("/api/v1/auth/company/dossier/").json()["status"], "DRAFT")

    def test_expired_invitation_and_rotation(self):
        inv = self.invite()
        AccountInvitation.objects.filter(user_id=inv["id"]).update(expires_at=timezone.now()-timedelta(seconds=1))
        self.assertEqual(self.activate(inv["code"]).status_code, 400)
        payload = {"phone":"70000002", "role":"TRAVELER", "reason":"Code perdu", "confirm":True}
        response = self.post(self.client, self.reissue_url, payload)
        self.assertEqual(response.status_code, 200, response.content)
        new_code = response.json()["code"]
        self.assertNotEqual(new_code, inv["code"])
        self.assertEqual(self.activate(inv["code"]).status_code, 400)
        self.assertEqual(self.activate(new_code).status_code, 200)
        self.assertEqual(self.post(self.client, self.reissue_url, payload).status_code, 409)

    def test_requires_mfa_and_csrf(self):
        self.assertEqual(self.post(self.guest, self.create_url, self.person).status_code, 401)
        traveler = User.objects.create_user(username="ordinary", role="TRAVELER")
        self.guest.force_login(traveler)
        self.assertEqual(self.post(self.guest, self.create_url, self.person).status_code, 403)
        self.guest.force_login(self.admin)
        self.assertIn(self.post(self.guest, self.create_url, self.person).status_code, (401,403))
        csrf = Client(enforce_csrf_checks=True)
        force_mfa_login(csrf, self.admin)
        self.assertEqual(self.post(csrf, self.create_url, self.person).status_code, 403)
        self.assertFalse(AccountInvitation.objects.exists())

    def test_duplicate_and_direct_activation_blocked(self):
        inv = self.invite()
        self.assertEqual(self.post(self.client, self.create_url, self.person).status_code, 409)
        url = f"/api/v1/auth/supervision/travelers/{inv['id']}/"
        response = self.post(self.client, url, {"active": True, "expected_active": False, "reason":"Activation manuelle", "confirm": True})
        self.assertEqual(response.status_code, 409)
        self.assertFalse(User.objects.get(pk=inv["id"]).is_active)
        self.assertEqual(AccountInvitation.objects.count(), 1)
        self.assertEqual(self.activate("x"*43).status_code, 400)
        self.assertEqual(self.activate(inv["code"], password_confirmation="different").status_code, 400)
