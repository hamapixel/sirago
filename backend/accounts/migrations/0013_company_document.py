from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [("accounts", "0012_company_dossier")]
    operations = [
        migrations.CreateModel(
            name="CompanyDocument",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("kind", models.CharField(max_length=24)),
                ("encrypted_content", models.BinaryField(editable=False)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("dossier", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="documents", to="accounts.companydossier")),
            ],
            options={"constraints": [models.UniqueConstraint(fields=("dossier", "kind"), name="kyb_unique_document")]},
        ),
    ]
