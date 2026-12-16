from django.conf import settings

from . import mailer
from .models import Conversation, Profile


def shell(request):
    data = {
        "google_on": bool(settings.GOOGLE_CLIENT_ID and settings.GOOGLE_CLIENT_SECRET),
        "email_on": mailer.is_configured(),
        "app_version": "8.0",
    }
    if request.user.is_authenticated:
        profile = Profile.objects.filter(user=request.user).first()
        display = (profile.nickname if profile else "") or request.user.username.split("@")[0]
        data.update({
            "profile": profile,
            "max_chars": settings.MAX_FILE_CHARS,
            "plan": profile.active_plan() if profile else None,
            "display_name": display,
            "initial": display[:1].upper(),
            "recents": Conversation.objects.filter(user=request.user)[:8],
        })
    return data
