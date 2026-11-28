from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [("accounts", "0011_notification_booking_id")]
    operations = [
        migrations.CreateModel(
            name="CompanyDossier",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("details", models.JSONField(default=dict)),
                ("status", models.CharField(choices=[("DRAFT","Brouillon"),("SUBMITTED","Soumis"),("CORRECTION","À compléter"),("VERIFIED","Vérifié")], default="DRAFT", max_length=16)),
                ("revision", models.PositiveBigIntegerField(default=0)),
                ("correction_reason", models.CharField(blank=True, default="", max_length=300)),
                ("submitted_at", models.DateTimeField(blank=True, null=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("company", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name="dossier", to="accounts.company")),
            ],
        ),
    ]
