from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [("chat", "0002_pages")]
    operations = [
        migrations.AddField("profile", "full_name", models.CharField(blank=True, max_length=80)),
        migrations.AddField("profile", "nickname", models.CharField(blank=True, max_length=40)),
        migrations.AddField("profile", "avatar", models.TextField(blank=True)),
        migrations.AddField("profile", "google_sub", models.CharField(blank=True, max_length=64, null=True, unique=True)),
        migrations.AddField("profile", "use_memory", models.BooleanField(default=True)),
        migrations.CreateModel(
            name="Memory",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("content", models.CharField(max_length=500)),
                ("created", models.DateTimeField(auto_now_add=True)),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["id"]},
        ),
    ]
