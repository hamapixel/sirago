from django.test import TestCase,Client,override_settings
from fleet.models import Route
from .test_helpers import force_mfa_login
from .models import Notification
from django.core.cache import cache
from .models import Company,CompanyAgent,User

class AgentTests(TestCase):
    def setUp(self):
        cache.clear()
        self.owner=User.objects.create_user(username="owner",role=User.Role.COMPANY)
        self.company=Company.objects.create(owner=self.owner,name="Transport",city="Bamako",address="Gare",status="VERIFIED")
        Route.objects.create(company=self.company,origin='Bamako',destination='Sikasso',boarding_point='Gare A',arrival_point='Gare B',duration_minutes=420,price=8000)
        self.client.force_login(self.owner)
        self.url="/api/v1/auth/company/agents/"
        self.payload={"first_name":"Awa","last_name":"Test","phone":"70000002","email":"","role":"CONTROLLER","station_city":"Bamako","station_name":"Gare A","hired_on":"2024-01-01","identity_checked":True,"password":"Fleuve!Agent2026","password_confirmation":"Fleuve!Agent2026"}
    def post(self,url,values):
        return self.client.post(url,values,content_type="application/json")
    def create(self):
        r=self.post(self.url,self.payload)
        self.assertEqual(r.status_code,201,r.content)
        return CompanyAgent.objects.get(pk=r.json()["id"])
    def test_creation_and_login(self):
        a=self.create()
        self.assertTrue(a.user.check_password(self.payload["password"]))
        self.assertNotIn("password",self.client.get(self.url).json()["items"][0])
        self.client.logout()
        r=self.post("/api/v1/auth/login/",{"identifier":"70000002","password":self.payload["password"]})
        self.assertEqual(r.status_code,403)
        # This test checks normal login after review; the actual approval is tested separately.
        CompanyAgent.objects.filter(pk=a.pk).update(review_status="VERIFIED")
        r=self.post("/api/v1/auth/login/",{"identifier":"70000002","password":self.payload["password"]})
        self.assertEqual(r.status_code,200,r.content)
        self.assertEqual(r.json()["company_role"],"CONTROLLER")
        self.assertEqual(r.json()["company"]["name"],self.company.name)
        self.assertEqual(self.client.get(self.url).status_code,403)
        self.assertEqual(self.post(self.url,self.payload).status_code,403)
    def test_disable_revokes_session_and_reenable(self):
        a=self.create()
        agent=Client()
        agent.force_login(a.user)
        self.assertEqual(self.post(self.url+str(a.pk)+"/",{"action":"disable"}).status_code,200)
        self.assertEqual(agent.get("/api/v1/auth/me/").status_code,401)
        self.assertEqual(self.post(self.url+str(a.pk)+"/",{"action":"enable","password":"Nouveau!Agent2026","password_confirmation":"Nouveau!Agent2026"}).status_code,200)
        self.assertEqual(agent.get("/api/v1/auth/me/").status_code,401)
        a.user.refresh_from_db()
        self.assertTrue(a.user.check_password("Nouveau!Agent2026"))
        self.assertFalse(a.user.check_password(self.payload["password"]))
    def test_other_company_and_duplicate(self):
        a=self.create()
        self.assertEqual(self.post(self.url,self.payload).status_code,409)
        other=User.objects.create_user(username="other",role=User.Role.COMPANY)
        Company.objects.create(owner=other,name="Autre",city="Bamako",address="Gare",status="VERIFIED")
        self.client.force_login(other)
        self.assertEqual(self.client.get(self.url).json()["items"],[])
        self.assertEqual(self.post(self.url+str(a.pk)+"/",{"action":"disable"}).status_code,404)
    def test_role_change_and_csrf(self):
        a=self.create()
        self.assertEqual(self.post(self.url+str(a.pk)+"/",{"action":"role","role":"CLERK"}).status_code,200)
        a.refresh_from_db()
        self.assertEqual(a.role,"CLERK")
        self.assertEqual(self.post(self.url+str(a.pk)+"/",{"action":"role","role":"OWNER"}).status_code,400)
        c=Client(enforce_csrf_checks=True)
        c.force_login(self.owner)
        self.assertEqual(c.post(self.url,self.payload,content_type="application/json").status_code,403)

    def test_professional_profile_and_validation(self):
        admin=User.objects.create_superuser(username="agent-admin")
        self.assertEqual(self.post(self.url,{**self.payload,"identity_checked":False}).status_code,400)
        self.assertEqual(self.post(self.url,{**self.payload,"station_name":"Gare inconnue"}).status_code,400)
        a=self.create()
        row=self.client.get(self.url).json()["items"][0]
        self.assertEqual(row["matricule"],f"SRG-AG-{a.pk:08d}")
        self.assertEqual(row["station_name"],"Gare A")
        self.assertIsNotNone(row["identity_checked_at"])
        self.assertEqual(a.identity_checked_by_id,self.owner.pk)
        self.assertTrue(Notification.objects.filter(recipient=admin,title="Nouvel agent déclaré").exists())
        url=self.url+str(a.pk)+"/"
        v={"action":"profile","station_city":"Bamako","station_name":"Gare A","hired_on":"2025-01-01","identity_checked":True}
        self.assertEqual(self.post(url,{**v,"station_name":"Autre gare"}).status_code,400)
        self.assertEqual(self.post(url,v).status_code,200)
        a.refresh_from_db()
        self.assertEqual(a.hired_on.isoformat(),"2025-01-01")

    @override_settings(SIRAGO_ADMIN_MFA_REQUIRED=True)
    def test_admin_reads_agent_profile_only_with_mfa(self):
        a=self.create()
        url=f"/api/v1/auth/supervision/companies/{self.company.pk}/"
        self.assertEqual(self.client.get(url).status_code,403)
        admin=User.objects.create_superuser(username="agent-admin-mfa")
        client=Client()
        client.force_login(admin)
        self.assertEqual(client.get(url).status_code,401)
        force_mfa_login(client,admin)
        r=client.get(url)
        self.assertEqual(r.status_code,200,r.content)
        row=r.json()["agents"][0]
        self.assertEqual(row["id"],a.pk)
        self.assertNotIn("password",row)
