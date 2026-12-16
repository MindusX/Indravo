from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [("chat", "0004_payments")]
    operations = [
        migrations.AddField("conversation", "titled", models.BooleanField(default=False)),
        migrations.CreateModel(
            name="Quota",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("session_start", models.DateTimeField(blank=True, null=True)),
                ("session_count", models.PositiveIntegerField(default=0)),
                ("week_start", models.DateTimeField(blank=True, null=True)),
                ("week_count", models.PositiveIntegerField(default=0)),
                ("user", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, to=settings.AUTH_USER_MODEL)),
            ],
        ),
    ]
