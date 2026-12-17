"""Connexion par e-mail et par Google."""
import json
import secrets
import urllib.parse
import urllib.request

from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.contrib.auth.models import User
from django.db.models import Q
from django.shortcuts import redirect
from django.urls import reverse

from .i18n import TEXTS, lang_of
from .models import Profile


BAD_LOGIN = {
    "fr": "Adresse e-mail ou mot de passe incorrect.",
    "en": "Incorrect email address or password.",
    "es": "Correo o contraseña incorrectos.",
}


class EmailLoginForm(AuthenticationForm):
    def get_invalid_login_error(self):
        language = lang_of(self.request) if self.request else "fr"
        return forms.ValidationError(BAD_LOGIN.get(language, BAD_LOGIN["fr"]), code="invalid_login")

    def clean_username(self):
        value = self.cleaned_data["username"].strip()
        # les comptes e-mail sont en minuscules ; l'admin garde son nom tel quel
        return value.lower() if "@" in value else value


class EmailSignupForm(UserCreationForm):
    username = forms.EmailField(max_length=150)

    def clean_username(self):
        email = self.cleaned_data["username"].strip().lower()
        if User.objects.filter(Q(username__iexact=email) | Q(email__iexact=email)).exists():
            raise forms.ValidationError(TEXTS["fr"]["email_taken"])
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = user.username
        if commit:
            user.save()
        return user


def redirect_uri(request):
    return settings.GOOGLE_REDIRECT_URI or request.build_absolute_uri(reverse("google_callback"))


def google_start(request):
    if not (settings.GOOGLE_CLIENT_ID and settings.GOOGLE_CLIENT_SECRET):
        return redirect("login")
    state = secrets.token_urlsafe(24)
    request.session["google_state"] = state
    query = urllib.parse.urlencode({
        "client_id": settings.GOOGLE_CLIENT_ID,
        "redirect_uri": redirect_uri(request),
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "prompt": "select_account",
    })
    return redirect("https://accounts.google.com/o/oauth2/v2/auth?" + query)


def fetch_google_user(code, uri):
    body = urllib.parse.urlencode({
        "code": code,
        "client_id": settings.GOOGLE_CLIENT_ID,
        "client_secret": settings.GOOGLE_CLIENT_SECRET,
        "redirect_uri": uri,
        "grant_type": "authorization_code",
    }).encode()
    with urllib.request.urlopen("https://oauth2.googleapis.com/token", data=body, timeout=15) as response:
        token = json.load(response)["access_token"]
    info = urllib.request.Request(
        "https://openidconnect.googleapis.com/v1/userinfo", headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(info, timeout=15) as response:
        return json.load(response)


def google_callback(request):
    t = TEXTS[lang_of(request)]

    def fail(key, to="login"):
        messages.error(request, t[key])
        return redirect(to)

    state = request.session.pop("google_state", None)
    code = request.GET.get("code")
    if not state or request.GET.get("state") != state or not code:
        return fail("google_fail")
    try:
        data = fetch_google_user(code, redirect_uri(request))
        sub, email = str(data["sub"]), data["email"].lower()
        verified = data.get("email_verified") is True
    except Exception:
        return fail("google_fail")
    if not verified:
        return fail("google_fail")

    linked = Profile.objects.filter(google_sub=sub).select_related("user").first()
    if request.user.is_authenticated:
        if linked and linked.user != request.user:
            return fail("google_fail", "home")
        Profile.objects.update_or_create(user=request.user, defaults={"google_sub": sub})
        messages.success(request, t["linked"])
        return redirect("home")
    if linked:
        user = linked.user
        if not user.is_active:
            return fail("google_fail")
    else:
        # jamais de liaison automatique : l'adresse d'un compte e-mail n'a pas été vérifiée
        # une inscription jamais confirmée laisse la place au propriétaire Google de l'adresse
        User.objects.filter(username=email, is_active=False, profile__pending_verification=True).delete()
        existing = User.objects.filter(Q(username__iexact=email) | Q(email__iexact=email)).first()
        if existing:
            # liaison seulement si le propriétaire a prouvé l'adresse ; sinon risque de compte piégé
            if not (existing.is_active and Profile.objects.filter(user=existing, email_verified=True, google_sub=None).exists()):
                return fail("google_exists")
            Profile.objects.filter(user=existing).update(google_sub=sub)
            user = existing
        else:
            user = User.objects.create_user(username=email[:150], email=email)
            Profile.objects.create(user=user, google_sub=sub, email_verified=True,
                                   full_name=data.get("name", "")[:80])
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    return redirect("home")
