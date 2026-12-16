import logging
import re
from urllib.parse import urlsplit

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.forms import PasswordChangeForm, UserCreationForm
from django.db import transaction
from django.db.models import F, Sum
from django.http import HttpResponse, JsonResponse, StreamingHttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .i18n import LANGUAGES, TEXTS, lang_of
from .llm import stream_reply
from .models import Conversation, Message, Profile, Project, Usage

logger = logging.getLogger(__name__)


def health(request):
    return HttpResponse("ok")


def privacy(request):
    return render(request, "privacy.html")


def signup(request):
    form = UserCreationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        login(request, form.save())
        return redirect("home")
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
        "conversations": conversations[:30],
        "current": current,
        "history": current.messages.all() if current else [],
    })


@login_required
@require_POST
def delete(request, pk):
    get_object_or_404(Conversation, pk=pk, user=request.user).delete()
    return redirect("home")


def take_quota(user):
    today = timezone.localdate()
    total = Usage.objects.filter(day=today).aggregate(n=Sum("count"))["n"] or 0
    if total >= settings.GLOBAL_DAILY_LIMIT:
        return False
    with transaction.atomic():
        usage, _ = Usage.objects.get_or_create(user=user, day=today)
        return Usage.objects.filter(pk=usage.pk, count__lt=settings.DAILY_LIMIT).update(count=F("count") + 1) == 1


@login_required
@require_POST
def send(request):
    t = TEXTS[lang_of(request)]
    text = request.POST.get("message", "").strip()
    regenerate = request.POST.get("regenerate") == "1"
    if not regenerate and (not text or len(text) > 30000):
        return JsonResponse({"error": t["invalid"]}, status=400)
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
    if not take_quota(request.user):
        return JsonResponse({"error": t["limit"]}, status=429)
    if conversation is None:
        conversation = Conversation.objects.create(user=request.user, project=project, title=text[:80])
    old = None
    if regenerate:
        last = conversation.messages.order_by("-id").first()
        old = last if last.role == "assistant" else None
    else:
        Message.objects.create(conversation=conversation, role="user", content=text)
    items = conversation.messages.order_by("-id")
    if old:
        items = items.exclude(pk=old.pk)
    recent = list(items[:20])[::-1]
    history = [{"role": m.role, "content": m.content} for m in recent]

    profile = Profile.objects.filter(user=request.user).first()
    extra = "\n".join(filter(None, [
        profile.instructions if profile else "",
        conversation.project.instructions if conversation.project else "",
    ]))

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


@login_required
def chats(request):
    q = request.GET.get("q", "").strip()
    items = Conversation.objects.filter(user=request.user)
    if q:
        items = items.filter(title__icontains=q)
    return render(request, "chats.html", {"items": items, "q": q})


@login_required
@require_POST
def rename(request, pk):
    conversation = get_object_or_404(Conversation, pk=pk, user=request.user)
    title = request.POST.get("title", "").strip()[:80]
    if title:
        conversation.title = title
        conversation.save(update_fields=["title"])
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


@login_required
def creations(request):
    found = []
    replies = Message.objects.filter(conversation__user=request.user, role="assistant", content__contains="```")
    for message in replies.select_related("conversation").order_by("-id")[:100]:
        for code in re.findall(r"```[^\n]*\n(.*?)```", message.content, re.S):
            found.append({"code": code, "conversation": message.conversation})
    return render(request, "creations.html", {"items": found})


@login_required
def settings_page(request):
    profile, _ = Profile.objects.get_or_create(user=request.user)
    action = request.POST.get("action")
    t = TEXTS[lang_of(request)]
    password_form = PasswordChangeForm(request.user, request.POST if action == "password" else None)
    if action == "preferences":
        profile.instructions = request.POST.get("instructions", "")[:2000]
        profile.save()
        response = redirect("settings")
        lang = request.POST.get("lang")
        if lang in LANGUAGES:
            response.set_cookie("lang", lang, max_age=31536000, samesite="Lax", secure=not settings.DEBUG)
        response.set_cookie("theme", request.POST.get("theme", "dark")[:5], max_age=31536000, samesite="Lax", secure=not settings.DEBUG)
        return response
    if action == "password" and password_form.is_valid():
        update_session_auth_hash(request, password_form.save())
        messages.success(request, t["saved"])
        return redirect("settings")
    if action == "delete":
        if request.user.check_password(request.POST.get("password", "")):
            user = request.user
            logout(request)
            user.delete()
            return redirect("signup")
        messages.error(request, t["wrong_password"])
    return render(request, "settings.html", {"profile": profile, "password_form": password_form})


@login_required
def export(request):
    data = {
        "username": request.user.username,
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


@login_required
def usage(request):
    today = Usage.objects.filter(user=request.user, day=timezone.localdate()).first()
    return render(request, "usage.html", {"count": today.count if today else 0, "limit": settings.DAILY_LIMIT})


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
