"""Code à 6 chiffres envoyé par e-mail après l'inscription, comme sur Mindus Forge."""
import secrets
import time

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.models import User
from django.core.cache import cache
from django.shortcuts import redirect, render
from django.utils.crypto import constant_time_compare, salted_hmac

from . import mailer
from .i18n import TEXTS, lang_of
from .models import Profile

KEY = "pending_signup"
TTL, WAIT, MAX_TRIES, MAX_SENDS = 600, 30, 5, 5


def allowed(request, action, limit):
    """Frein simple par adresse IP (par processus) contre l'envoi d'e-mails en masse."""
    # Render place plusieurs relais devant l'application : le dernier maillon n'est pas le visiteur
    ip = (request.META.get("HTTP_CF_CONNECTING_IP")
          or request.META.get("HTTP_X_FORWARDED_FOR", request.META.get("REMOTE_ADDR", "")).split(",")[0].strip())
    key = f"rl:{action}:{ip}"
    cache.add(key, 0, 3600)
    return cache.incr(key) <= limit


def digest(user_id, code):
    return salted_hmac("indravo.signup", f"{user_id}:{code}", algorithm="sha256").hexdigest()


def send_code(request, user, sends=1):
    code = f"{secrets.randbelow(10 ** 6):06d}"
    now = int(time.time())
    request.session[KEY] = {"u": user.pk, "h": digest(user.pk, code), "x": now + TTL, "s": now, "t": 0, "n": sends}
    return mailer.send_mail(user.email, f"{code} : votre code Indravo",
                            f"Votre code de confirmation Indravo est : {code}\n\n"
                            "Il est valable 10 minutes. Ne le partagez avec personne.\n"
                            "Si vous n'êtes pas à l'origine de cette inscription, ignorez ce message.")


def verify_code(request):
    t = TEXTS[lang_of(request)]
    pending = request.session.get(KEY)
    user = User.objects.filter(pk=pending["u"], profile__pending_verification=True).first() if pending else None
    if not user:
        return redirect("signup")
    if request.method == "POST" and request.POST.get("action") == "resend":
        if time.time() - pending["s"] < WAIT or pending["n"] >= MAX_SENDS or not allowed(request, "resend", 10):
            messages.error(request, t["code_wait"])
        elif send_code(request, user, pending["n"] + 1):
            messages.success(request, t["code_sent"])
        else:
            messages.error(request, t["mail_fail"])
        return redirect("verify_code")
    if request.method == "POST":
        code = request.POST.get("code", "").strip()
        if pending["t"] >= MAX_TRIES or time.time() > pending["x"] or not constant_time_compare(digest(user.pk, code), pending["h"]):
            pending["t"] += 1
            request.session[KEY] = pending
            messages.error(request, t["code_bad"])
            return redirect("verify_code")
        user.is_active = True
        user.save(update_fields=["is_active"])
        Profile.objects.filter(user=user).update(pending_verification=False, email_verified=True)
        del request.session[KEY]
        login(request, user, backend="django.contrib.auth.backends.ModelBackend")
        mailer.send_mail(user.email, "Bienvenue sur Indravo", "Votre compte Indravo est activé. Bonne découverte !")
        return redirect("home")
    return render(request, "registration/verify_code.html")
