"""Limites comme sur Claude : une session de 5 heures et une limite par semaine."""
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import F, Sum
from django.utils import timezone

from .models import Profile, Quota, Usage

SESSION, WEEK = timedelta(hours=5), timedelta(days=7)


def tier_of(user):
    profile = Profile.objects.filter(user=user).first()
    plan = profile.active_plan() if profile else None
    return plan if plan in settings.PLANS else "free"


def current(start, count, length, now):
    """Une fenêtre expirée repart à zéro."""
    return (start, count) if start and now - start < length else (None, 0)


def wait_text(delta):
    minutes = max(1, int(delta.total_seconds() // 60))
    days, hours = minutes // 1440, minutes // 60
    if days:
        return f"{days} j {hours % 24} h"
    return f"{hours} h {minutes % 60:02d}" if hours else f"{minutes} min"


def take(user, t):
    """Compte un message. Retourne None si autorisé, sinon le texte à afficher."""
    tier = tier_of(user)
    plan = settings.PLANS[tier]
    today, now = timezone.localdate(), timezone.now()
    if tier == "free":
        total = Usage.objects.filter(day=today).aggregate(n=Sum("count"))["n"] or 0
        if total >= settings.GLOBAL_DAILY_LIMIT:
            return t["limit"]
    with transaction.atomic():
        Quota.objects.get_or_create(user=user)
        quota = Quota.objects.select_for_update().get(user=user)
        s_start, s_count = current(quota.session_start, quota.session_count, SESSION, now)
        w_start, w_count = current(quota.week_start, quota.week_count, WEEK, now)
        if w_count >= plan["w"]:
            return f"{t['limit_week']} {t['resets_in']} {wait_text((w_start or now) + WEEK - now)}."
        if plan["h"] is not None and s_count >= plan["h"]:
            return f"{t['limit_5h']} {t['resets_in']} {wait_text((s_start or now) + SESSION - now)}."
        quota.session_start, quota.session_count = s_start or now, s_count + 1
        quota.week_start, quota.week_count = w_start or now, w_count + 1
        quota.save()
        usage, _ = Usage.objects.get_or_create(user=user, day=today)
        Usage.objects.filter(pk=usage.pk).update(count=F("count") + 1)
    return None


def bars(user, t):
    """Données des jauges de la page Facturation."""
    plan = settings.PLANS[tier_of(user)]
    quota = Quota.objects.filter(user=user).first()
    now, result = timezone.now(), []
    for label, limit, prefix, length in (("w5h", plan["h"], "session", SESSION), ("wweek", plan["w"], "week", WEEK)):
        if limit is None:
            continue
        start, count = current(getattr(quota, prefix + "_start", None), getattr(quota, prefix + "_count", 0), length, now)
        result.append({"label": t[label], "count": count, "limit": limit,
                       "note": f"{t['resets_in']} {wait_text(start + length - now)}" if start else t["not_started"]})
    return result
