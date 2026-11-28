from django.db import migrations, models
import django.db.models.deletion
from django.conf import settings


class Migration(migrations.Migration):
    dependencies = [("accounts", "0013_company_document")]
    operations = [
        migrations.AddField(model_name="companyagent", name="station_city", field=models.CharField(blank=True, default="", max_length=100)),
        migrations.AddField(model_name="companyagent", name="station_name", field=models.CharField(blank=True, default="", max_length=200)),
        migrations.AddField(model_name="companyagent", name="hired_on", field=models.DateField(blank=True, null=True)),
        migrations.AddField(model_name="companyagent", name="identity_checked_at", field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name="companyagent", name="identity_checked_by", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="checked_agents", to=settings.AUTH_USER_MODEL)),
    ]
