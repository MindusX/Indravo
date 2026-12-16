from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


def pk():
    return models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")


def user_fk():
    return models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to=settings.AUTH_USER_MODEL)


class Migration(migrations.Migration):
    initial = True
    dependencies = [migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(
            name="Conversation",
            fields=[
                ("id", pk()),
                ("title", models.CharField(max_length=80)),
                ("created", models.DateTimeField(auto_now_add=True)),
                ("user", user_fk()),
            ],
            options={"ordering": ["-created"]},
        ),
        migrations.CreateModel(
            name="Message",
            fields=[
                ("id", pk()),
                ("role", models.CharField(choices=[("user", "user"), ("assistant", "assistant")], max_length=10)),
                ("content", models.TextField()),
                ("created", models.DateTimeField(auto_now_add=True)),
                ("conversation", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="messages", to="chat.conversation")),
            ],
            options={"ordering": ["id"]},
        ),
        migrations.CreateModel(
            name="Usage",
            fields=[
                ("id", pk()),
                ("day", models.DateField()),
                ("count", models.PositiveIntegerField(default=0)),
                ("user", user_fk()),
            ],
        ),
        migrations.AddConstraint(
            model_name="usage",
            constraint=models.UniqueConstraint(fields=("user", "day"), name="one_usage_per_day"),
        ),
    ]
