from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("chat", "0005_quota_titles")]
    operations = [
        migrations.AddField("message", "images", models.JSONField(blank=True, default=list)),
    ]
