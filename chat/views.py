import json
import logging
import re
from urllib.parse import urlsplit

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.models import User
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.forms import PasswordChangeForm
from django.core.cache import cache
from django.db import transaction
from django.db.models import F, Q, Sum
from django.http import Http404, HttpResponse, JsonResponse, StreamingHttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .i18n import LANGUAGES, TEXTS, lang_of
from . import mailer, quota
from .files import make_pdf, make_zip, safe_name
from .auth import EmailSignupForm
from .llm import build_history, make_title, stream_reply, transcribe
from .reader import read_file
from .verify import allowed, send_code
from .models import Conversation, Memory, Message, Profile, Project, Usage

logger = logging.getLogger(__name__)


def health(request):
    return HttpResponse("ok")


def privacy(request):
    return render(request, "privacy.html")


def signup(request):
    t = TEXTS[lang_of(request)]
    must_verify = mailer.is_configured() and settings.EMAIL_VERIFICATION
    if request.method == "POST":
        if not allowed(request, "signup", 8):
            messages.error(request, t["too_many"])
            return redirect("signup")
        # une inscription jamais confirmée ne bloque pas l'adresse
        email = request.POST.get("username", "").strip().lower()
        User.objects.filter(username=email, is_active=False, profile__pending_verification=True).delete()
    form = EmailSignupForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        if not must_verify:
            login(request, user, backend="django.contrib.auth.backends.ModelBackend")
            return redirect("home")
        user.is_active = False
        user.save(update_fields=["is_active"])
        Profile.objects.create(user=user, pending_verification=True)
        if not send_code(request, user):
            user.delete()
            messages.error(request, t["mail_fail"])
            return redirect("signup")
        return redirect("verify_code")
    return render(request, "registration/signup.html", {"form": form})


@login_required
def home(request, pk=None):
    conversations = Conversation.objects.filter(user=request.user)
    current = get_object_or_404(conversations, pk=pk) if pk else None
    project = None
    pid = request.GET.get("projet", "")
    if not current and pid.isdecimal():
        project = get_object_or_404(Project, pk=pid, user=request.user)
    return render(request, "chat.html", {
        "project": project or (current.project if current else None),
        "incognito": not current and request.GET.get("prive") == "1",
        "current": current,
        "history": current.messages.all() if current else [],
    })


@login_required
@require_POST
def delete(request, pk):
    get_object_or_404(Conversation, pk=pk, user=request.user).delete()
    return redirect("home")


STYLES = {
    "concise": "Réponds de façon brève et directe.",
    "detailed": "Réponds de façon détaillée, avec des exemples.",
}


def build_extra(user, profile, style, project_instructions):
    parts = [style, project_instructions]
    if profile:
        if profile.nickname:
            parts.append(f"L'utilisateur souhaite être appelé : {profile.nickname}")
        parts.append(profile.instructions)
    if not profile or profile.use_memory:
        notes = [f"- {m.content}" for m in Memory.objects.filter(user=user)[:30]]
        if notes:
            parts.append("À retenir sur l'utilisateur :\n" + "\n".join(notes))
    return "\n".join(filter(None, parts))


def clean_images(value):
    """N'accepte que de petites images JPEG préparées par la page."""
    if not isinstance(value, list):
        return []
    return [u for u in value if isinstance(u, str) and u.startswith("data:image/jpeg;base64,")
            and len(u) <= 1_500_000][:settings.MAX_IMAGES]


def posted_images(request):
    try:
        return clean_images(json.loads(request.POST.get("images") or "[]"))
    except ValueError:
        return []


def max_message():
    return settings.MAX_FILE_CHARS + 12000


def send_incognito(request, text, style, t):
    """Rien n'est écrit en base, hormis le compteur d'utilisation."""
    try:
        history = [
            {"role": m["role"], "content": str(m["content"])[:max_message()],
             "images": clean_images(m.get("images"))}
            for m in json.loads(request.POST.get("history", "[]"))
            if m["role"] in ("user", "assistant")
        ][-20:]
    except (ValueError, KeyError, TypeError):
        return JsonResponse({"error": t["error"]}, status=400)
    if request.POST.get("regenerate") != "1":
        images = posted_images(request)
        if images and not settings.LLM_VISION_MODEL:
            return JsonResponse({"error": t["no_vision"]}, status=400)
        if not text or len(text) > max_message():
            return JsonResponse({"error": t["invalid"]}, status=400)
        history.append({"role": "user", "content": text, "images": images})
    if not history:
        return JsonResponse({"error": t["invalid"]}, status=400)
    refusal = quota.take(request.user, t)
    if refusal:
        return JsonResponse({"error": refusal}, status=429)

    def generate():
        try:
            yield from stream_reply(build_history(history), style)
        except Exception:
            logger.exception("Erreur du fournisseur de modèle")
            yield f"\n[{t['unavailable']}]"

    response = StreamingHttpResponse(generate(), content_type="text/plain; charset=utf-8")
    response["X-Conversation-Id"] = "incognito"
    response["Cache-Control"] = "no-cache"
    response["X-Accel-Buffering"] = "no"
    return response


@login_required
@require_POST
def send(request):
    t = TEXTS[lang_of(request)]
    text = request.POST.get("message", "").strip()
    style = STYLES.get(request.POST.get("style", ""), "")
    if request.POST.get("incognito") == "1":
        return send_incognito(request, text, style, t)
    regenerate = request.POST.get("regenerate") == "1"
    if not regenerate and (not text or len(text) > max_message()):
        return JsonResponse({"error": t["invalid"]}, status=400)
    images = [] if regenerate else posted_images(request)
    if images and not settings.LLM_VISION_MODEL:
        return JsonResponse({"error": t["no_vision"]}, status=400)
    conversation = None
    cid = request.POST.get("conversation", "")
    if cid:
        if not cid.isdecimal():
            return JsonResponse({"error": "Conversation invalide."}, status=400)
        conversation = get_object_or_404(Conversation, pk=cid, user=request.user)
    project = None
    pid = request.POST.get("project", "")
    if conversation is None and pid.isdecimal():
        project = get_object_or_404(Project, pk=pid, user=request.user)
    if regenerate and (conversation is None or not conversation.messages.exists()):
        return JsonResponse({"error": t["error"]}, status=400)
    refusal = quota.take(request.user, t)
    if refusal:
        return JsonResponse({"error": refusal}, status=429)
    if conversation is None:
        conversation = Conversation.objects.create(user=request.user, project=project, title=t["new_chat"])
    old = None
    if regenerate:
        last = conversation.messages.order_by("-id").first()
        old = last if last.role == "assistant" else None
    else:
        Message.objects.create(conversation=conversation, role="user", content=text, images=images)
    items = conversation.messages.order_by("-id")
    if old:
        items = items.exclude(pk=old.pk)
    recent = list(items[:20])[::-1]
    history = build_history([{"role": m.role, "content": m.content, "images": m.images} for m in recent])

    profile = Profile.objects.filter(user=request.user).first()
    extra = build_extra(request.user, profile, style,
                        conversation.project.instructions if conversation.project else "")

    def generate():
        parts = []
        failed = False
        try:
            for part in stream_reply(history, extra):
                parts.append(part)
                yield part
        except Exception:
            failed = True
            logger.exception("Erreur du fournisseur de modèle")
            yield f"\n[{t['unavailable']}]"
        finally:
            if parts:
                # l'ancienne réponse n'est remplacée que si la nouvelle a abouti
                if old and not failed:
                    old.delete()
                Message.objects.create(conversation=conversation, role="assistant", content="".join(parts))

    response = StreamingHttpResponse(generate(), content_type="text/plain; charset=utf-8")
    response["X-Conversation-Id"] = str(conversation.pk)
    response["Cache-Control"] = "no-cache"
    response["X-Accel-Buffering"] = "no"
    return response


def without_files(content):
    """Retire le contenu des fichiers joints (le nom reste)."""
    return re.sub(r"\[\[(?:fichier|image): ([^\]\n]*)\]\](?:\n(`{5,})\n.*?\n\2)?", r"\1", content, flags=re.S).strip()


AUDIO_VIDEO = ("flac", "mp3", "mp4", "mpeg", "mpga", "m4a", "ogg", "wav", "webm", "opus", "aac", "mov", "amr", "3gp")


@login_required
@require_POST
def read_upload(request):
    """Transforme un fichier joint ou un message vocal en texte."""
    t = TEXTS[lang_of(request)]
    upload = request.FILES.get("file")
    if not upload or upload.size > 25 * 1024 * 1024:
        return JsonResponse({"error": t["toolarge"]}, status=400)
    key = f"read:{request.user.pk}"
    cache.add(key, 0, 3600)
    if cache.incr(key) > 60:
        return JsonResponse({"error": t["too_many"]}, status=429)
    name = upload.name[-120:]
    kind = upload.content_type or ""
    if name.lower().rsplit(".", 1)[-1] in AUDIO_VIDEO or kind.startswith(("audio/", "video/")):
        language = request.POST.get("language", "")[:2]
        try:
            text = transcribe(name, upload.read(), language if language.isalpha() else "")
        except Exception:
            logger.exception("Transcription impossible")
            return JsonResponse({"error": t["no_audio"]}, status=502)
    else:
        try:
            text = read_file(name, upload.read(), settings.MAX_FILE_CHARS)
        except ValueError:
            return JsonResponse({"error": t["toolarge"]}, status=400)
    if len(text) > settings.MAX_FILE_CHARS:
        text = text[:settings.MAX_FILE_CHARS] + "\n" + t["truncated"]
    return JsonResponse({"text": text})


@login_required
@require_POST
def make_conversation_title(request, pk):
    """Appelé une fois après la première réponse : l'IA nomme la discussion."""
    conversation = get_object_or_404(Conversation, pk=pk, user=request.user)
    if not conversation.titled:
        first = conversation.messages.filter(role="user").order_by("id").first()
        if first:
            # réservé avant l'appel : un seul appel à l'IA par discussion
            if Conversation.objects.filter(pk=pk, titled=False).update(titled=True):
                try:
                    title = make_title(without_files(first.content))
                except Exception:
                    logger.exception("Titre non généré")
                    title = ""
                conversation.title = title or " ".join(without_files(first.content).split()[:5])[:60]
                conversation.save(update_fields=["title"])
    return JsonResponse({"title": conversation.title})


@login_required
@require_POST
def download_file(request):
    """PDF ou ZIP à partir du contenu envoyé par la page."""
    try:
        data = json.loads(request.POST["data"])
        if len(request.POST["data"]) > 600000:
            raise ValueError
        name = safe_name(data.get("name", ""), "indravo").split("/")[-1].rsplit(".", 1)[0] or "indravo"
        if data["kind"] == "pdf":
            content, kind, name = make_pdf(str(data["content"])[:200000], name), "application/pdf", name + ".pdf"
        elif data["kind"] == "zip":
            content, kind, name = make_zip(data["files"]), "application/zip", name + ".zip"
        else:
            raise ValueError
    except (KeyError, ValueError, TypeError, AttributeError):
        return JsonResponse({"error": "invalid"}, status=400)
    response = HttpResponse(content, content_type=kind)
    response["Content-Disposition"] = f'attachment; filename="{name.encode("ascii", "ignore").decode() or "indravo"}"'
    return response


@login_required
def chats(request):
    q = request.GET.get("q", "").strip()
    items = Conversation.objects.filter(user=request.user)
    if q:
        items = items.filter(Q(title__icontains=q) | Q(messages__content__icontains=q)).distinct()
    return render(request, "chats.html", {"items": items, "q": q})


@login_required
@require_POST
def rename(request, pk):
    conversation = get_object_or_404(Conversation, pk=pk, user=request.user)
    title = request.POST.get("title", "").strip()[:80]
    if title:
        conversation.title, conversation.titled = title, True
        conversation.save(update_fields=["title", "titled"])
    return redirect("chats")


@login_required
def projects(request):
    if request.method == "POST":
        name = request.POST.get("name", "").strip()[:80]
        if name:
            project = Project.objects.create(user=request.user, name=name)
            return redirect("project", pk=project.pk)
    return render(request, "projects.html", {"items": Project.objects.filter(user=request.user)})


@login_required
def project_detail(request, pk):
    project = get_object_or_404(Project, pk=pk, user=request.user)
    if request.method == "POST":
        if request.POST.get("action") == "delete":
            project.delete()
            return redirect("projects")
        project.name = request.POST.get("name", "").strip()[:80] or project.name
        project.instructions = request.POST.get("instructions", "")[:4000]
        project.save()
        return redirect("project", pk=pk)
    return render(request, "project.html", {"project": project})


def code_blocks(user):
    replies = Message.objects.filter(conversation__user=user, role="assistant", content__contains="```")
    for message in replies.select_related("conversation").order_by("-id")[:100]:
        for _, lang, code in re.findall(r"(`{3,4})([\w+-]*)[^\n]*\n(.*?)\1", message.content, re.S):
            yield {"lang": lang.lower(), "code": code, "conversation": message.conversation}


@login_required
def code_page(request):
    items = [b for b in code_blocks(request.user) if b["lang"] not in ("html", "svg")]
    return render(request, "code.html", {"items": items})


@login_required
def artifacts(request):
    items = [b for b in code_blocks(request.user) if b["lang"] in ("html", "svg")]
    return render(request, "artifacts.html", {"items": items})


CONNECTORS = [
    ("Gmail", "E-mail"), ("Google Calendar", "Agenda"), ("Google Drive", "Fichiers"),
    ("Google Sheets", "Tableurs"), ("Notion", "Notes"), ("GitHub", "Code"),
    ("Slack", "Messagerie"), ("Canva", "Design"), ("WhatsApp", "Messagerie"),
]


@login_required
def connectors(request):
    return render(request, "connectors.html", {"items": CONNECTORS})


SECTIONS = {
    "compte": "account", "facturation": "billing", "apparence": "appearance",
    "indravo": "yours", "capacites": "capabilities", "notifications": "notifications",
    "confidentialite": "privacy", "bien-etre": "wellbeing", "application": "application",
    "voix": "voice_set",
}


def set_cookie(response, name, value):
    response.set_cookie(name, value, max_age=31536000, samesite="Lax", secure=not settings.DEBUG)


@login_required
def settings_home(request):
    return render(request, "settings.html")


@login_required
def settings_section(request, section):
    if section not in SECTIONS:
        raise Http404
    key = SECTIONS[section]
    t = TEXTS[lang_of(request)]
    profile, _ = Profile.objects.get_or_create(user=request.user)
    action = request.POST.get("action")
    password_form = PasswordChangeForm(request.user, request.POST if action == "password" else None)
    done = redirect("settings_section", section=section)
    if action == "account":
        profile.full_name = request.POST.get("full_name", "").strip()[:80]
        profile.nickname = request.POST.get("nickname", "").strip()[:40]
        avatar = request.POST.get("avatar", "")
        if len(avatar) < 60000 and re.fullmatch(r"data:image/jpeg;base64,[A-Za-z0-9+/=]+", avatar):
            profile.avatar = avatar
        profile.save()
    elif action == "appearance":
        lang, theme = request.POST.get("lang"), request.POST.get("theme")
        if lang in LANGUAGES:
            set_cookie(done, "lang", lang)
        if theme in ("light", "dark", "system"):
            set_cookie(done, "theme", theme)
    elif action == "instructions":
        profile.instructions = request.POST.get("instructions", "")[:2000]
        profile.use_memory = request.POST.get("use_memory") == "on"
        profile.save()
    elif action == "memory_add":
        content = request.POST.get("content", "").strip()[:500]
        if content and Memory.objects.filter(user=request.user).count() < 30:
            Memory.objects.create(user=request.user, content=content)
    elif action == "memory_delete" and request.POST.get("id", "").isdecimal():
        Memory.objects.filter(user=request.user, pk=request.POST["id"]).delete()
    elif action == "password" and password_form.is_valid():
        update_session_auth_hash(request, password_form.save())
    elif action == "delete":
        user = request.user
        if user.has_usable_password():
            ok = user.check_password(request.POST.get("password", ""))
        else:
            ok = request.POST.get("password", "") == user.username
        if ok:
            logout(request)
            user.delete()
            return redirect("signup")
        messages.error(request, t["wrong_password"])
        return done
    else:
        action = None
    if action and not (action == "password" and password_form.errors):
        messages.success(request, t["saved"])
        return done
    return render(request, "settings_section.html", {
        "section": section, "title": t[key], "profile": profile,
        "password_form": password_form, "has_password": request.user.has_usable_password(),
        "memories": Memory.objects.filter(user=request.user),
        "bars": quota.bars(request.user, TEXTS[lang_of(request)]),
    })


LEGAL = {"utilisation": ("usage_policy", "policy_text"), "conditions": ("terms", "terms_text"),
         "licences": ("licenses", "licenses_text")}


def legal(request, page):
    if page not in LEGAL:
        raise Http404
    t = TEXTS[lang_of(request)]
    title, body = LEGAL[page]
    return render(request, "legal.html", {"title": t[title], "body": t[body]})


def download(request):
    return render(request, "download.html")


def offline(request):
    return render(request, "offline.html")


def service_worker(request):
    source = (settings.BASE_DIR / "static" / "sw.js").read_text(encoding="utf-8")
    response = HttpResponse(source, content_type="text/javascript")
    response["Cache-Control"] = "no-cache"
    return response


@login_required
def export(request):
    data = {
        "username": request.user.username,
        "memory": list(Memory.objects.filter(user=request.user).values_list("content", flat=True)),
        "instructions": getattr(Profile.objects.filter(user=request.user).first(), "instructions", ""),
        "projects": list(Project.objects.filter(user=request.user).values("name", "instructions")),
        "conversations": [
            {"title": c.title, "messages": list(c.messages.values("role", "content", "created"))}
            for c in Conversation.objects.filter(user=request.user)
        ],
    }
    response = JsonResponse(data, json_dumps_params={"ensure_ascii": False, "indent": 2})
    response["Content-Disposition"] = 'attachment; filename="indravo.json"'
    return response


def help_page(request):
    return render(request, "help.html")


@user_passes_test(lambda u: u.is_superuser)
def api_status(request):
    """Réservé à l'administrateur. La clé n'est jamais affichée."""
    return render(request, "status.html", {
        "host": urlsplit(settings.LLM_API_URL).hostname,
        "model": settings.LLM_MODEL,
        "has_key": bool(settings.LLM_API_KEY),
    })
