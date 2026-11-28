import time
from datetime import timedelta
from unittest.mock import patch

import pyotp
from django.core.cache import cache
from django.test import Client, TestCase, override_settings
from django.utils import timezone
from .models import AdminMFA, AdminAction, Company, CompanyAgent, User
from .test_helpers import force_mfa_login


@override_settings(SIRAGO_ADMIN_MFA_REQUIRED=True, SIRAGO_COMPANY_MFA_REQUIRED=True)
class CompanyMFATests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.password = "Fleuve!MfaTest2026"
        self.owner = User.objects.create_user(username="owner-mfa", role="COMPANY",
            phone="+22370000011", password=self.password)
        self.company = Company.objects.create(owner=self.owner, name="Transport Demo",
            city="Bamako", address="Gare", status="PENDING")
        self.admin = User.objects.create_superuser(username="super-mfa-owner")
        self.administration = Client()
        force_mfa_login(self.administration, self.admin)
        self.url = f"/api/v1/auth/supervision/companies/{self.company.pk}/mfa/issue/"
        self.now = int(time.time())
        clock = patch("accounts.mfa.time.time", return_value=self.now)
        clock.start()
        self.addCleanup(clock.stop)

    def post(self, path, body, client=None):
        return (client or self.client).post(path, body, content_type="application/json")

    def issue(self, reset=False):
        response = self.post(self.url, {"reset": reset, "expected_enabled": reset,
            "reason": "Identité du responsable contrôlée", "confirm": True}, self.administration)
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()["code"]

    def login_owner(self):
        return self.post("/api/v1/auth/login/", {"identifier": self.owner.phone, "password": self.password})

    def setup_factor(self):
        token = self.issue()
        response = self.login_owner()
        self.assertEqual(response.json(), {"mfa_required": True, "stage": "enroll", "role": "COMPANY"})
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertEqual(self.client.get("/api/v1/auth/company/dossier/").status_code, 401)
        response = self.post("/api/v1/auth/mfa/enroll/", {"activation_code": token})
        self.assertEqual(response.status_code, 200, response.content)
        secret = response.json()["secret"]
        response = self.post("/api/v1/auth/mfa/verify/", {"code": self.code(secret)})
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["account"]["company"]["status"], "PENDING")
        return secret, response.json()["recovery_codes"]

    def code(self, secret, offset=0):
        return pyotp.TOTP(secret).generate_otp(self.now // 30 + offset)

    def test_password_only_and_legacy_sessions_denied(self):
        legacy = Client()
        legacy.force_login(self.owner)
        self.assertEqual(legacy.get("/api/v1/company/dashboard/").status_code, 401)
        self.assertEqual(self.login_owner().json()["stage"], "enroll")
        self.assertEqual(self.client.get("/api/v1/auth/me/").status_code, 401)
        self.assertEqual(self.post("/api/v1/auth/mfa/enroll/", {"activation_code": "0"*48}).status_code, 400)
        self.assertEqual(self.client.get("/api/v1/auth/company/dossier/").status_code, 401)

    def test_enrollment_replay_recovery_and_role_isolation(self):
        secret, codes = self.setup_factor()
        self.assertEqual(len(codes), 8)
        self.assertEqual(self.client.get("/api/v1/auth/company/dossier/").status_code, 200)
        self.assertEqual(self.client.get("/api/v1/auth/supervision/").status_code, 403)
        self.post("/api/v1/auth/logout/", {})
        self.assertEqual(self.login_owner().json()["stage"], "verify")
        self.assertEqual(self.post("/api/v1/auth/mfa/verify/", {"code": self.code(secret)}).status_code, 400)
        self.assertEqual(self.post("/api/v1/auth/mfa/verify/", {"code": codes[0]}).status_code, 200)
        self.post("/api/v1/auth/logout/", {})
        self.login_owner()
        self.assertEqual(self.post("/api/v1/auth/mfa/verify/", {"code": codes[0]}).status_code, 400)
        self.assertEqual(self.post("/api/v1/auth/mfa/verify/", {"code": self.code(secret, 1)}).status_code, 200)

    def test_operator_reset_revokes_previous_session_and_codes(self):
        secret, codes = self.setup_factor()
        token = self.issue(reset=True)
        self.assertEqual(self.client.get("/api/v1/auth/me/").status_code, 401)
        self.assertTrue(AdminAction.objects.filter(target_id=self.company.pk, after="MFA_RESET").exists())
        self.assertEqual(self.login_owner().json()["stage"], "enroll")
        self.assertEqual(self.post("/api/v1/auth/mfa/verify/", {"code": codes[0]}).status_code, 400)
        response = self.post("/api/v1/auth/mfa/enroll/", {"activation_code": token})
        self.assertEqual(response.status_code, 200)
        self.assertNotEqual(response.json()["secret"], secret)

    def test_issue_requires_superadmin_mfa_and_expiring_code(self):
        body = {"reset": False, "expected_enabled": False, "reason": "Identité vérifiée", "confirm": True}
        self.assertEqual(self.post(self.url, body).status_code, 401)
        legacy = Client()
        legacy.force_login(self.admin)
        self.assertEqual(self.post(self.url, body, legacy).status_code, 401)
        traveler = User.objects.create_user(username="travel-mfa", role="TRAVELER")
        legacy.force_login(traveler)
        self.assertEqual(self.post(self.url, body, legacy).status_code, 403)
        token = self.issue()
        AdminMFA.objects.filter(user=self.owner).update(enrollment_expires=timezone.now()-timedelta(seconds=1))
        self.login_owner()
        self.assertEqual(self.post("/api/v1/auth/mfa/enroll/", {"activation_code": token}).status_code, 400)

    def test_self_registration_does_not_create_authenticated_session(self):
        response = self.post("/api/v1/auth/register/company/", {"first_name": "Awa", "last_name": "Test",
            "phone": "70000012", "email": "", "company_name": "Transport Test",
            "city": "Bamako", "address": "Gare", "registration_number": "",
            "password": self.password, "password_confirmation": self.password, "terms": True})
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["role"], "COMPANY")
        self.assertTrue(response.json()["mfa_required"])
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_travelers_and_agents_keep_normal_login(self):
        self.company.status = "VERIFIED"
        self.company.save(update_fields=["status"])
        agent = User.objects.create_user(username="agent-mfa", role="COMPANY", phone="+22370000013",
            password=self.password)
        CompanyAgent.objects.create(user=agent, company=self.company, role="CLERK")
        User.objects.create_user(username="traveler-mfa", role="TRAVELER", phone="+22370000014",
            password=self.password)
        for phone, role in ((agent.phone, "COMPANY"), ("+22370000014", "TRAVELER")):
            response = self.post("/api/v1/auth/login/", {"identifier": phone, "password": self.password})
            self.assertEqual(response.json()["role"], role)
            self.assertNotIn("mfa_required", response.json())
            self.post("/api/v1/auth/logout/", {})
