from io import BytesIO
from PIL import Image
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.utils import timezone
from fleet.models import Route
from .models import AgentDocument, AdminAction, Company, CompanyAgent, User
from .test_helpers import force_mfa_login


@override_settings(SIRAGO_ADMIN_MFA_REQUIRED=True, SIRAGO_COMPANY_MFA_REQUIRED=False,
                   SIRAGO_AGENT_REVIEW_REQUIRED=True)
class AgentReviewTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.owner = User.objects.create_user(username="review-owner", role="COMPANY")
        self.company = Company.objects.create(owner=self.owner,name="Transport Demo",city="Bamako",address="Gare",status="VERIFIED")
        Route.objects.create(company=self.company,origin="Bamako",destination="Sikasso",boarding_point="Gare A",arrival_point="Gare B",duration_minutes=420,price=8000)
        self.admin = User.objects.create_superuser(username="review-admin")
        self.supervision = Client()
        force_mfa_login(self.supervision,self.admin)
        self.client.force_login(self.owner)
        self.password = "Fleuve!Agent2026"
        self.create_url = "/api/v1/auth/company/agents/"
        r = self.client.post(self.create_url,{"first_name":"Awa","last_name":"Test","phone":"70000002","email":"",
            "role":"CLERK","station_city":"Bamako","station_name":"Gare A","hired_on":"2024-01-01","identity_checked":True,
            "password":self.password,"password_confirmation":self.password},content_type="application/json")
        self.assertEqual(r.status_code,201,r.content)
        self.agent = CompanyAgent.objects.get(pk=r.json()["id"])
        self.base = self.create_url+str(self.agent.pk)+"/"
        self.admin_base = f"/api/v1/auth/supervision/companies/{self.company.pk}/agents/{self.agent.pk}/"
        self.guest = Client()

    def scan(self):
        out = BytesIO()
        Image.new("RGB",(120,80),"white").save(out,format="PNG")
        return SimpleUploadedFile("scan.png",out.getvalue(),content_type="image/png")

    def upload(self,kind,revision):
        return self.client.post(self.base+"documents/"+kind+"/",{"revision":str(revision),"file":self.scan()})

    def review(self,action,revision,docs=None,client=None):
        return (client or self.supervision).post(self.admin_base+"review/",{
            "action":action,"revision":revision,"reviewed_documents":docs or [],
            "reason":"Contrôle administratif", "confirm":True},content_type="application/json")

    def login(self):
        return self.guest.post("/api/v1/auth/login/",{"identifier":"70000002","password":self.password},content_type="application/json")

    def prepare(self):
        self.assertEqual(self.upload("ID_FRONT",0).status_code,200)
        self.assertEqual(self.upload("ID_BACK",1).status_code,200)

    def approve(self):
        self.prepare()
        r=self.review("approve",2,["ID_FRONT","ID_BACK"])
        self.assertEqual(r.status_code,200,r.content)

    def test_pending_documents_and_approval(self):
        self.assertEqual(self.login().status_code,403)
        self.assertEqual(self.review("approve",0,["ID_FRONT","ID_BACK"]).status_code,409)
        self.prepare()
        self.assertEqual(self.review("approve",1,["ID_FRONT","ID_BACK"]).status_code,409)
        self.assertEqual(self.review("approve",2,["ID_FRONT"]).status_code,409)
        self.assertEqual(self.review("approve",2,["ID_FRONT","ID_BACK"]).status_code,200)
        self.assertEqual(self.login().status_code,200)
        self.assertTrue(AdminAction.objects.filter(target_type="AGENT",target_id=self.agent.pk,after="VERIFIED").exists())

    def test_private_scans_and_corruption(self):
        self.prepare()
        url=self.base+"documents/ID_FRONT/"
        row=AgentDocument.objects.get(agent=self.agent,kind="ID_FRONT")
        self.assertFalse(bytes(row.encrypted_content).startswith(b"\xff\xd8"))
        response=self.client.get(url)
        self.assertEqual(response.status_code,200)
        self.assertTrue(response.content.startswith(b"\xff\xd8"))
        self.assertIn("no-store",response["Cache-Control"])
        self.assertEqual(self.guest.get(url).status_code,401)
        other=User.objects.create_user(username="review-other",role="COMPANY")
        Company.objects.create(owner=other,name="Autre",city="Bamako",address="Gare",status="VERIFIED")
        self.guest.force_login(other)
        self.assertEqual(self.guest.get(url).status_code,404)
        self.assertEqual(self.guest.get(self.admin_base+"documents/ID_FRONT/").status_code,403)
        self.assertEqual(self.supervision.get(self.admin_base+"documents/ID_FRONT/").status_code,200)
        self.assertTrue(AdminAction.objects.filter(after="AGENT_DOC_READ",target_id=self.agent.pk).exists())
        row.encrypted_content=AgentDocument.objects.get(agent=self.agent,kind="ID_BACK").encrypted_content
        row.save(update_fields=["encrypted_content"])
        self.assertEqual(self.review("approve",2,["ID_FRONT","ID_BACK"]).status_code,409)

    def test_suspension_revokes_and_owner_cannot_bypass(self):
        self.approve()
        self.assertEqual(self.login().status_code,200)
        self.assertEqual(self.review("suspend",3).status_code,200)
        self.assertEqual(self.guest.get("/api/v1/auth/me/").status_code,401)
        self.assertEqual(self.login().status_code,403)
        for action in ("enable","reset_password","profile","role"):
            r=self.client.post(self.base,{"action":action,"password":self.password,"password_confirmation":self.password},content_type="application/json")
            self.assertEqual(r.status_code,403)
        self.assertEqual(self.upload("ID_FRONT",4).status_code,403)
        self.assertEqual(self.review("approve",4,["ID_FRONT","ID_BACK"]).status_code,200)
        self.assertEqual(self.login().status_code,200)

    def test_profile_change_requires_new_review(self):
        self.approve()
        self.assertEqual(self.login().status_code,200)
        r=self.client.post(self.base,{"action":"role","role":"CONTROLLER"},content_type="application/json")
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.json()["review_status"],"PENDING")
        self.assertEqual(self.guest.get("/api/v1/auth/me/").status_code,401)
        self.assertEqual(self.login().status_code,403)
        self.assertEqual(self.review("approve",3,["ID_FRONT","ID_BACK"]).status_code,409)
        self.assertEqual(self.review("approve",4,["ID_FRONT","ID_BACK"]).status_code,200)
        self.assertEqual(self.login().json()["company_role"],"CONTROLLER")

    def test_legacy_denied_and_admin_mfa_required(self):
        CompanyAgent.objects.filter(pk=self.agent.pk).update(review_status="LEGACY")
        self.assertEqual(self.login().status_code,403)
        self.guest.force_login(self.agent.user)
        self.assertEqual(self.guest.get("/api/v1/company/departures/").status_code,401)
        self.assertEqual(self.review("suspend",0,client=self.client).status_code,403)
        self.guest.force_login(self.admin)
        self.assertEqual(self.review("suspend",0,client=self.guest).status_code,401)

    def test_suspended_incomplete_agent_can_only_be_reopened_by_admin(self):
        self.assertEqual(self.review("suspend",0).status_code,200)
        self.assertEqual(self.upload("ID_FRONT",1).status_code,403)
        self.assertEqual(self.review("reopen",1,client=self.client).status_code,403)
        self.assertEqual(self.review("reopen",1).status_code,200)
        self.assertEqual(self.login().status_code,403)
        self.assertEqual(self.upload("ID_FRONT",2).status_code,200)
        self.assertEqual(self.upload("ID_BACK",3).status_code,200)
        self.assertEqual(self.review("approve",4,["ID_FRONT","ID_BACK"]).status_code,200)
        self.assertEqual(self.login().status_code,200)
