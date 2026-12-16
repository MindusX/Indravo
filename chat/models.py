from django.conf import settings
from django.db import models
from django.utils import timezone


class Profile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    instructions = models.TextField(blank=True, max_length=2000)
    full_name = models.CharField(blank=True, max_length=80)
    nickname = models.CharField(blank=True, max_length=40)
    avatar = models.TextField(blank=True)
    google_sub = models.CharField(null=True, blank=True, unique=True, max_length=64)
    use_memory = models.BooleanField(default=True)
    pending_verification = models.BooleanField(default=False)
    email_verified = models.BooleanField(default=False)
    plan = models.CharField(blank=True, max_length=10)
    plan_until = models.DateTimeField(null=True, blank=True)

    def active_plan(self):
        if self.plan and self.plan_until and self.plan_until > timezone.now():
            return self.plan
        return None


class Memory(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    content = models.CharField(max_length=500)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]


class Project(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    name = models.CharField(max_length=80)
    instructions = models.TextField(blank=True, max_length=4000)

    class Meta:
        ordering = ["name"]


class Conversation(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    project = models.ForeignKey(Project, null=True, blank=True, on_delete=models.SET_NULL, related_name="conversations")
    title = models.CharField(max_length=80)
    titled = models.BooleanField(default=False)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created"]

    def __str__(self):
        return self.title


class Message(models.Model):
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="messages")
    role = models.CharField(max_length=10, choices=[("user", "user"), ("assistant", "assistant")])
    content = models.TextField()
    images = models.JSONField(default=list, blank=True)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]


class Usage(models.Model):
    """Compteur quotidien, conservé même si une conversation est supprimée."""
    # conservé après suppression du compte, pour que la limite globale tienne
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    day = models.DateField()
    count = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "day"], name="one_usage_per_day")]


class Payment(models.Model):
    # conservé si le compte est supprimé (trace comptable)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    reference = models.CharField(max_length=60, unique=True)
    transaction_id = models.CharField(max_length=80, null=True, blank=True, unique=True)
    plan = models.CharField(max_length=10)
    method = models.CharField(max_length=10)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=3)
    status = models.CharField(max_length=30, default="creating")
    payment_url = models.TextField(blank=True)
    client_secret = models.TextField(blank=True)
    publishable_key = models.CharField(max_length=255, blank=True)
    created = models.DateTimeField(auto_now_add=True)
    paid_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created"]


class Quota(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    session_start = models.DateTimeField(null=True, blank=True)
    session_count = models.PositiveIntegerField(default=0)
    week_start = models.DateTimeField(null=True, blank=True)
    week_count = models.PositiveIntegerField(default=0)
