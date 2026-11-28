from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [("accounts", "0015_account_invitation")]
    operations = [
        migrations.AddField(model_name="companyagent", name="review_status", field=models.CharField(max_length=16, default="LEGACY", choices=[("LEGACY","À régulariser"),("PENDING","En attente"),("VERIFIED","Vérifié"),("SUSPENDED","Suspendu")])),
        migrations.AddField(model_name="companyagent", name="review_revision", field=models.PositiveBigIntegerField(default=0)),
        migrations.CreateModel(
            name="AgentDocument",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("kind", models.CharField(max_length=16)),
                ("encrypted_content", models.BinaryField(editable=False)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("agent", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="identity_documents", to="accounts.companyagent")),
            ],
            options={"constraints": [models.UniqueConstraint(fields=("agent","kind"), name="agent_unique_document")]},
        ),
    ]
