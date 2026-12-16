"""Forfaits payés par Tranzak (même principe que Mindus Forge).

Le montant est calculé par le serveur ; un forfait n'est activé qu'après vérification
auprès de Tranzak, jamais sur la seule foi du retour du navigateur.
"""
import hashlib
import hmac
import json
import logging
import urllib.error
import urllib.request
import uuid
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from . import mailer
from .i18n import TEXTS, lang_of
from .models import Payment, Profile

logger = logging.getLogger(__name__)
RANK = {"pro": 1, "max": 2, "ultra": 3}
OPEN = ["creating", "processing", "pending", "requires_payment_method"]


def ready():
    return bool(settings.TRANZAK_API_KEY and settings.TRANZAK_METHODS)


def api(method, path, body=None):
    request = urllib.request.Request(
        settings.TRANZAK_BASE_URL + path, method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"X-Api-Key": settings.TRANZAK_API_KEY, "Content-Type": "application/json",
                 "User-Agent": "Indravo/1.0"})
    try:
        with urllib.request.urlopen(request, timeout=25) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        raise ValueError(f"Tranzak {error.code}: {error.read().decode('utf-8', 'replace')[:250]}") from None


def fulfill(payment, remote):
    """Active le forfait une seule fois, après contrôle de chaque champ."""
    meta = remote.get("metadata") or {}
    if (str(remote.get("transaction_id")) != payment.transaction_id
            or str(remote.get("reference")) != payment.reference
            or Decimal(str(remote.get("amount", "0"))) != payment.amount
            or str(remote.get("currency", "")).upper() != payment.currency
            or meta.get("platform") != "indravo"
            or str(meta.get("user_id")) != str(payment.user_id)
            or meta.get("plan_type") != payment.plan):
        raise ValueError("Transaction incohérente")
    if remote.get("status") != "completed":
        return False
    with transaction.atomic():
        locked = Payment.objects.select_for_update().get(pk=payment.pk)
        if locked.status == "paid":
            return True
        if locked.user_id is None:
            raise ValueError("Compte supprimé")
        Profile.objects.get_or_create(user_id=locked.user_id)
        profile = Profile.objects.select_for_update().get(user_id=locked.user_id)
        now = timezone.now()
        # payer à nouveau le même forfait prolonge l'échéance
        offer = settings.OFFERS[locked.plan]
        start = profile.plan_until if profile.active_plan() == offer["tier"] else now
        profile.plan, profile.plan_until = offer["tier"], start + timedelta(days=offer["days"])
        profile.save(update_fields=["plan", "plan_until"])
        locked.status, locked.paid_at = "paid", now
        locked.save(update_fields=["status", "paid_at"])
    if locked.user and locked.user.email:
        mailer.send_mail(locked.user.email, "Paiement confirmé : Indravo",
                         f"Forfait {offer['name']} activé jusqu'au {profile.plan_until:%d/%m/%Y}.\n"
                         f"Montant : {locked.amount} {locked.currency}\nRéférence : {locked.reference}")
    return True


def refresh(payment):
    """Demande à Tranzak l'état réel d'un paiement non terminé."""
    if payment.status in ("paid", "failed") or not payment.transaction_id:
        return
    try:
        path = "/payments/" + payment.transaction_id
        status = (api("POST", path + "/verify").get("data") or {}).get("status")
        if status == "completed":
            fulfill(payment, api("GET", path).get("data") or {})
        elif status == "failed":
            Payment.objects.filter(pk=payment.pk).exclude(status="paid").update(status="failed")
    except Exception as error:
        logger.warning("Vérification différée %s : %s", payment.reference, str(error)[:200])
    payment.refresh_from_db()


@login_required
def plans(request):
    for payment in Payment.objects.filter(user=request.user, status__in=OPEN,
                                          created__gte=timezone.now() - timedelta(days=1))[:3]:
        refresh(payment)
    profile = Profile.objects.filter(user=request.user).first()
    active = profile.active_plan() if profile else None
    return render(request, "plans.html", {
        "offers": [{"key": k, **v, **settings.PLANS[v["tier"]], "name": v["name"],
                    "lower": RANK.get(v["tier"], 0) < RANK.get(active, 0)} for k, v in settings.OFFERS.items()],
        "free": settings.PLANS["free"], "active": active,
        "active_until": profile.plan_until if profile else None,
        "methods": settings.TRANZAK_METHODS, "pay_on": ready(),
        "test_mode": settings.TRANZAK_API_KEY.startswith("tk_test"),
    })


@login_required
@require_POST
def checkout(request):
    t = TEXTS[lang_of(request)]
    plan, method = request.POST.get("plan"), request.POST.get("method")
    if not ready() or plan not in settings.OFFERS or method not in settings.TRANZAK_METHODS:
        messages.error(request, t["pay_off"])
        return redirect("plans")
    profile = Profile.objects.filter(user=request.user).first()
    if profile and RANK[settings.OFFERS[plan]["tier"]] < RANK.get(profile.active_plan(), 0):
        messages.error(request, t["lower_plan"])
        return redirect("plans")
    # un paiement ouvert identique et récent est réutilisé : pas de double débit
    payment = Payment.objects.filter(
        user=request.user, plan=plan, method=method, status__in=OPEN[1:],
        created__gte=timezone.now() - timedelta(minutes=20)).first()
    if not payment:
        price = Decimal(settings.OFFERS[plan]["price"])
        payment = Payment.objects.create(user=request.user, reference="IV-" + uuid.uuid4().hex,
                                         plan=plan, method=method, amount=price, currency="USD")
        body = {"amount": float(price), "currency": "USD", "payment_method": method,
                "reference": payment.reference, "description": f"Indravo {settings.OFFERS[plan]['name']} - {settings.OFFERS[plan]['days']} jours",
                "customer_name": request.user.username,
                "metadata": {"platform": "indravo", "user_id": request.user.pk, "plan_type": plan}}
        if request.user.email:
            body["customer_email"] = request.user.email
        try:
            result = api("POST", "/payments", body)
            payment.transaction_id = str(result["transaction_id"])
            payment.amount = Decimal(str(result.get("amount", price)))
            payment.currency = str(result.get("currency", "USD")).upper()
            payment.status = str(result.get("status") or "processing")[:30]
            payment.payment_url = result.get("payment_url") or ""
            payment.client_secret = result.get("client_secret") or ""
            payment.publishable_key = result.get("publishable_key") or ""
            payment.save()
        except Exception as error:
            logger.error("Création Tranzak : %s", str(error)[:250])
            Payment.objects.filter(pk=payment.pk).update(status="failed_to_create")
            messages.error(request, t["pay_error"])
            return redirect("plans")
    return redirect("pay", reference=payment.reference)


@login_required
def pay(request, reference):
    payment = get_object_or_404(Payment, reference=reference, user=request.user)
    if payment.status == "paid":
        return redirect("payment_status", reference=reference)
    card = payment.method == "card"
    valid = (payment.client_secret and payment.publishable_key) if card else payment.payment_url.startswith("https://")
    if not valid:
        messages.error(request, TEXTS[lang_of(request)]["pay_error"])
        return redirect("plans")
    return render(request, "pay.html", {"payment": payment, "card": card})


@login_required
def payment_status(request, reference):
    payment = get_object_or_404(Payment, reference=reference, user=request.user)
    refresh(payment)
    return render(request, "payment_status.html", {"payment": payment})


@login_required
def payment_return(request):
    """URL de retour configurée chez Tranzak."""
    mine = Payment.objects.filter(user=request.user)
    payment = mine.filter(reference=request.GET.get("reference", "")).first() or mine.first()
    return redirect("payment_status", reference=payment.reference) if payment else redirect("plans")


@csrf_exempt
@require_POST
def webhook(request):
    secret = settings.TRANZAK_WEBHOOK_SECRET
    signature = request.headers.get("X-Tranzak-Signature", "")
    expected = hmac.new(secret.encode(), request.body, hashlib.sha256).hexdigest()
    if not secret or not hmac.compare_digest(signature.encode(), expected.encode()):
        return JsonResponse({"error": "signature"}, status=403)
    try:
        event = json.loads(request.body)
        data = event.get("data") or {}
        payment = Payment.objects.filter(transaction_id=str(data.get("transaction_id") or "")).first()
        if not payment:
            return JsonResponse({"status": "ignored"})
        remote = api("GET", "/payments/" + payment.transaction_id).get("data") or {}
        if remote.get("status") == "completed":
            fulfill(payment, remote)
        elif remote.get("status") == "failed":
            Payment.objects.filter(pk=payment.pk).exclude(status="paid").update(status="failed")
    except Exception as error:
        logger.warning("Webhook non traité : %s", str(error)[:200])
        return JsonResponse({"error": "retry"}, status=500)
    return JsonResponse({"status": "processed"})
