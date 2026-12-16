"""Envoi d'e-mails : Brevo ou Resend (HTTPS), sinon SMTP. Mêmes variables que Mindus Forge."""
import json
import logging
import os
import smtplib
import ssl
import urllib.request
from email.message import EmailMessage
from email.utils import parseaddr

from django.core.mail.backends.base import BaseEmailBackend

logger = logging.getLogger(__name__)


def env(name, default=""):
    return os.environ.get(name, default).strip()


def provider():
    if not env("MAIL_FROM"):
        return ""
    if env("BREVO_API_KEY"):
        return "brevo"
    if env("RESEND_API_KEY"):
        return "resend"
    if env("SMTP_HOST"):
        return "smtp"
    return ""


def is_configured():
    return bool(provider())


def post(url, headers, payload):
    request = urllib.request.Request(url, data=json.dumps(payload).encode(), method="POST", headers={
        "Content-Type": "application/json", "User-Agent": "Indravo/1.0", **headers})
    with urllib.request.urlopen(request, timeout=15) as response:
        return 200 <= response.status < 300


def send_mail(to, subject, text):
    """Ne lève jamais d'exception : retourne True ou False."""
    to = parseaddr(to.replace("\r", "").replace("\n", ""))[1]
    subject = " ".join(subject.split())[:200]
    kind = provider()
    if not kind or "@" not in to:
        return False
    try:
        if kind == "brevo":
            name, address = parseaddr(env("MAIL_FROM"))
            return post("https://api.brevo.com/v3/smtp/email", {"api-key": env("BREVO_API_KEY")}, {
                "sender": {"name": name or "Indravo", "email": address},
                "to": [{"email": to}], "subject": subject, "textContent": text})
        if kind == "resend":
            return post("https://api.resend.com/emails", {"Authorization": f"Bearer {env('RESEND_API_KEY')}"},
                        {"from": env("MAIL_FROM"), "to": [to], "subject": subject, "text": text})
        message = EmailMessage()
        message["From"], message["To"], message["Subject"] = env("MAIL_FROM"), to, subject
        message.set_content(text)
        port, context = int(env("SMTP_PORT", "587")), ssl.create_default_context()
        if env("SMTP_SECURITY") == "ssl":
            server = smtplib.SMTP_SSL(env("SMTP_HOST"), port, timeout=15, context=context)
        else:
            server = smtplib.SMTP(env("SMTP_HOST"), port, timeout=15)
            server.starttls(context=context)
        with server:
            if env("SMTP_USER"):
                server.login(env("SMTP_USER"), env("SMTP_PASSWORD").replace(" ", ""))
            server.send_message(message)
        return True
    except Exception as error:
        logger.error("E-mail non envoyé (%s) : %s: %s", kind, type(error).__name__, str(error)[:200])
        return False


class Backend(BaseEmailBackend):
    """Utilisé par Django pour « mot de passe oublié »."""

    def send_messages(self, email_messages):
        return sum(1 for m in email_messages for to in m.to if send_mail(to, m.subject, m.body))
