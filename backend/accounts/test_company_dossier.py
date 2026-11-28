from io import BytesIO
from PIL import Image
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.cache import cache
from django.test import Client, TestCase, override_settings
from .models import Company, CompanyDossier, CompanyDocument, CompanyAgent, User, Notification, AdminAction
from .test_helpers import force_mfa_login
from .company_dossier import FIELDS
from .company_documents import REQUIRED, encrypt


@override_settings(SIRAGO_ADMIN_MFA_REQUIRED=True)
class CompanyDossierTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.owner=User.objects.create_user(username="kyb-owner",role=User.Role.COMPANY,first_name="Awa",last_name="Test")
        self.company=Company.objects.create(owner=self.owner,name="Transport Demo",city="Bamako",address="Gare")
        self.other=User.objects.create_user(username="kyb-other",role=User.Role.COMPANY)
        self.other_company=Company.objects.create(owner=self.other,name="Autre compagnie",city="Kayes",address="Gare")
        self.agent=User.objects.create_user(username="kyb-agent",role=User.Role.COMPANY)
        CompanyAgent.objects.create(company=self.company,user=self.agent,role="CLERK")
        self.admin=User.objects.create_superuser(username="kyb-admin")
        self.client.force_login(self.owner)
        self.base="/api/v1/auth/company/dossier/"
        self.review=f"/api/v1/auth/supervision/companies/{self.company.pk}/"
        self.values={key:"Exemple" for key in FIELDS}
        self.values.update(country="Mali",business_phone="70000000",business_email="demo@example.com",trade_name="Transport Demo",rccm="RCCM-TEST-123",nif="NIF-TEST-123")

    def prepare_documents(self):
        dossier, _ = CompanyDossier.objects.get_or_create(company=self.company)
        out = BytesIO()
        Image.new("RGB", (100,100), "white").save(out, format="JPEG")
        for kind in REQUIRED:
            CompanyDocument.objects.update_or_create(dossier=dossier,kind=kind,defaults={"encrypted_content":encrypt(dossier.pk,kind,out.getvalue())})

    def post(self,action="save",revision=0,details=None):
        return self.client.post(self.base,{"action":action,"revision":revision,"details":self.values if details is None else details},content_type="application/json")

    def test_owner_submission_notifies_admin_and_locks_dossier(self):
        draft=self.client.get(self.base)
        self.assertEqual(draft.status_code,200)
        self.assertIn("no-store",draft["Cache-Control"])
        self.assertFalse(CompanyDossier.objects.exists())
        self.assertEqual(self.post(details={"legal_name":"Essai"}).status_code,200)
        self.assertEqual(self.post("submit",1,{"legal_name":"Essai"}).status_code,400)
        self.assertEqual(self.post("submit",1).status_code,409)
        self.prepare_documents()
        self.assertEqual(self.post("submit",1).status_code,200)
        self.assertEqual(self.post("save",2).status_code,409)
        row=CompanyDossier.objects.get(company=self.company)
        self.assertEqual((row.status,row.revision,row.details["business_phone"]),("SUBMITTED",2,"+22370000000"))
        self.assertEqual(Notification.objects.filter(recipient=self.admin,kind="COMPANY_REVIEW").count(),1)
        self.company.refresh_from_db()
        self.assertEqual(self.company.status,"PENDING")

    def test_access_and_no_cross_company_disclosure(self):
        self.assertEqual(Client().get(self.base).status_code,401)
        self.prepare_documents()
        self.assertEqual(self.post("submit").status_code,200)
        other=Client()
        other.force_login(self.other)
        self.assertEqual(other.get(self.base).json()["details"]["trade_name"],"Autre compagnie")
        self.assertEqual(other.get(self.review).status_code,403)
        other.force_login(self.agent)
        self.assertEqual(other.get(self.base).status_code,403)
        other.force_login(self.admin)
        self.assertEqual(other.get(self.review).status_code,401)
        force_mfa_login(other,self.admin)
        self.assertEqual(other.get(self.review).json()["dossier"]["details"]["nif"],"NIF-TEST-123")
        self.assertEqual(other.get(self.base).status_code,403)
        csrf=Client(enforce_csrf_checks=True)
        csrf.force_login(self.owner)
        self.assertEqual(csrf.post(self.base,{},content_type="application/json").status_code,403)

    def test_correction_and_versioning(self):
        self.prepare_documents()
        self.assertEqual(self.post("submit").status_code,200)
        admin=Client()
        force_mfa_login(admin,self.admin)
        payload={"revision":1,"reason":"Corriger l’adresse du siège","confirm":True}
        self.assertEqual(admin.post(self.review+"dossier/correction/",payload,content_type="application/json").status_code,200)
        self.assertEqual(admin.post(self.review+"dossier/correction/",payload,content_type="application/json").status_code,409)
        self.assertEqual(AdminAction.objects.filter(target_type="COMPANY",after="KYB_CORRECTION").count(),1)
        self.assertEqual(self.client.get(self.base).json()["status"],"CORRECTION")
        self.assertEqual(self.post("submit",1).status_code,409)
        self.assertEqual(self.post("submit",2).status_code,200)
        approve={"status":"VERIFIED","expected_status":"PENDING","reason":"Validation manuelle","confirm":True}
        self.assertEqual(admin.post(self.review,approve,content_type="application/json").status_code,409)

    def test_invalid_fields_never_change_company_or_dossier(self):
        self.assertEqual(self.post(details={**self.values,"status":"VERIFIED"}).status_code,400)
        self.assertEqual(self.post(details={**self.values,"business_phone":"123"}).status_code,400)
        self.assertEqual(self.post(details={**self.values,"country":"Autre"}).status_code,400)
        self.assertFalse(CompanyDossier.objects.exists())
        self.company.refresh_from_db()
        self.assertEqual(self.company.status,"PENDING")

    def test_private_upload_normalizes_and_encrypts(self):
        self.assertEqual(self.post().status_code,200)
        url=self.base+"documents/RCCM/"
        def scan():
            out=BytesIO()
            Image.new("RGB",(80,100),"white").save(out,format="PNG")
            return SimpleUploadedFile("test.png",out.getvalue(),content_type="image/png")
        self.assertEqual(self.client.post(url,{"revision":"1","file":SimpleUploadedFile("fake.png",b"<script>bad</script>")}).status_code,400)
        result=self.client.post(url,{"revision":"1","file":scan()})
        self.assertEqual(result.status_code,200,result.content)
        self.assertEqual(result.json()["revision"],2)
        doc=CompanyDocument.objects.get()
        self.assertFalse(bytes(doc.encrypted_content).startswith(b"\xff\xd8"))
        response=self.client.get(url)
        self.assertEqual(response.status_code,200)
        self.assertEqual(response["Content-Type"],"image/jpeg")
        self.assertTrue(response.content.startswith(b"\xff\xd8"))
        self.assertIn("no-store",response["Cache-Control"])
        self.assertIn("attachment",response["Content-Disposition"])
        self.assertEqual(self.client.post(url,{"revision":"1","file":scan()}).status_code,409)
        csrf=Client(enforce_csrf_checks=True)
        csrf.force_login(self.owner)
        self.assertEqual(csrf.post(url,{"revision":"2","file":scan()}).status_code,403)
        other=Client()
        other.force_login(self.other)
        self.assertEqual(other.get(url).status_code,404)
        self.assertEqual(other.post(url,{"revision":"2","file":scan()}).status_code,409)
        self.assertEqual(other.get(self.review+"dossier/documents/RCCM/").status_code,403)
        other.force_login(self.agent)
        self.assertEqual(other.get(url).status_code,403)
        force_mfa_login(other,self.admin)
        self.assertEqual(other.get(self.review+"dossier/documents/RCCM/").status_code,200)
        self.assertTrue(AdminAction.objects.filter(after="KYB_DOC_READ").exists())

    def test_approval_requires_every_document_and_current_revision(self):
        self.prepare_documents()
        self.assertEqual(self.post("submit").status_code,200)
        admin=Client()
        force_mfa_login(admin,self.admin)
        url=self.review+"dossier/approve/"
        payload={"revision":1,"reviewed_documents":list(REQUIRED),"reason":"Pièces officielles vérifiées","confirm":True}
        self.assertEqual(self.client.post(self.base+"documents/RCCM/",{"revision":"1","file":SimpleUploadedFile("scan.png",b"fake")}).status_code,409)
        unauthorized=Client()
        unauthorized.force_login(self.other)
        self.assertEqual(unauthorized.post(url,payload,content_type="application/json").status_code,403)
        for invalid in ({**payload,"revision":0},{**payload,"reviewed_documents":[]},{**payload,"confirm":False}):
            self.assertIn(admin.post(url,invalid,content_type="application/json").status_code,(400,409))
        self.company.refresh_from_db()
        self.assertEqual(self.company.status,"PENDING")
        self.assertEqual(admin.post(url,payload,content_type="application/json").status_code,200)
        self.company.refresh_from_db()
        self.assertEqual(self.company.status,"VERIFIED")
        self.assertEqual(self.company.registration_number,self.values["rccm"])
        self.assertEqual(CompanyDossier.objects.get(company=self.company).status,"VERIFIED")
        self.assertTrue(AdminAction.objects.filter(after="KYB_VERIFIED").exists())
        self.assertTrue(Notification.objects.filter(recipient=self.owner,title="Dossier administratif validé").exists())
        self.assertEqual(admin.post(url,payload,content_type="application/json").status_code,409)

    def test_corrupted_document_blocks_approval(self):
        self.prepare_documents()
        self.assertEqual(self.post("submit").status_code,200)
        nif=CompanyDocument.objects.get(kind="NIF")
        CompanyDocument.objects.filter(kind="RCCM").update(encrypted_content=nif.encrypted_content)
        admin=Client()
        force_mfa_login(admin,self.admin)
        payload={"revision":1,"reviewed_documents":list(REQUIRED),"reason":"Vérification du dossier","confirm":True}
        self.assertEqual(admin.post(self.review+"dossier/approve/",payload,content_type="application/json").status_code,409)
        self.company.refresh_from_db()
        self.assertEqual(self.company.status,"PENDING")

    def test_verified_dossier_reopens_without_publishing_unapproved_identity(self):
        self.prepare_documents()
        self.assertEqual(self.post("submit").status_code,200)
        admin=Client()
        force_mfa_login(admin,self.admin)
        approve=self.review+"dossier/approve/"
        correction=self.review+"dossier/correction/"
        payload={"revision":1,"reviewed_documents":list(REQUIRED),"reason":"Pièces contrôlées","confirm":True}
        self.assertEqual(admin.post(approve,payload,content_type="application/json").status_code,200)
        self.company.refresh_from_db()
        original=self.company.name
        self.assertEqual(self.post("save",2).status_code,409)
        self.assertEqual(admin.post(correction,{"revision":2,"reason":"Modifier identité officielle","confirm":True},content_type="application/json").status_code,200)
        self.assertEqual(self.post("submit",3,{**self.values,"trade_name":"Nouveau nom"}).status_code,200)
        self.company.refresh_from_db()
        self.assertEqual(self.company.name,original)
        self.assertEqual(admin.post(approve,{**payload,"revision":4},content_type="application/json").status_code,200)
        self.company.refresh_from_db()
        self.assertEqual(self.company.name,"Nouveau nom")
        self.assertTrue(AdminAction.objects.filter(before="KYB_VERIFIED",after="KYB_CORRECTION").exists())

    def test_identity_readiness_rejects_unregularized_company(self):
        from io import StringIO
        from unittest.mock import patch
        from cryptography.fernet import Fernet
        from django.core.management import call_command, CommandError
        from django.test import override_settings
        self.company.status="VERIFIED"
        self.company.save(update_fields=["status"])
        output=StringIO()
        with patch.dict("os.environ",{"SIRAGO_ENV":"production","SIRAGO_KYB_KEY":Fernet.generate_key().decode("ascii")}):
            with override_settings(DEBUG=False,SIRAGO_ADMIN_MFA_REQUIRED=True,SIRAGO_COMPANY_MFA_REQUIRED=True,SIRAGO_AGENT_REVIEW_REQUIRED=True):
                with self.assertRaises(CommandError):
                    call_command("check_identity_readiness",stdout=StringIO(),stderr=output)
        self.assertIn("Compagnies actives avec dossier non régularisé : 1",output.getvalue())
        self.company.refresh_from_db()
        self.assertEqual(self.company.status,"VERIFIED")
