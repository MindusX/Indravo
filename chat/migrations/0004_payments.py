from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [("chat", "0003_account")]
    operations = [
        migrations.AddField("profile", "pending_verification", models.BooleanField(default=False)),
        migrations.AddField("profile", "email_verified", models.BooleanField(default=False)),
        migrations.AddField("profile", "plan", models.CharField(blank=True, max_length=10)),
        migrations.AddField("profile", "plan_until", models.DateTimeField(blank=True, null=True)),
        migrations.CreateModel(
            name="Payment",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("reference", models.CharField(max_length=60, unique=True)),
                ("transaction_id", models.CharField(blank=True, max_length=80, null=True, unique=True)),
                ("plan", models.CharField(max_length=10)),
                ("method", models.CharField(max_length=10)),
                ("amount", models.DecimalField(decimal_places=2, max_digits=12)),
                ("currency", models.CharField(max_length=3)),
                ("status", models.CharField(default="creating", max_length=30)),
                ("payment_url", models.TextField(blank=True)),
                ("client_secret", models.TextField(blank=True)),
                ("publishable_key", models.CharField(blank=True, max_length=255)),
                ("created", models.DateTimeField(auto_now_add=True)),
                ("paid_at", models.DateTimeField(blank=True, null=True)),
                ("user", models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-created"]},
        ),
    ]
