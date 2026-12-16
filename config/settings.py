import os
from pathlib import Path

import dj_database_url
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent
DEBUG = os.getenv("DEBUG", "0") == "1"

SECRET_KEY = os.getenv("SECRET_KEY") or ("dev-only-key" if DEBUG else "")
if not SECRET_KEY:
    raise ImproperlyConfigured("La variable SECRET_KEY est obligatoire.")

ALLOWED_HOSTS = [h.strip() for h in os.getenv("ALLOWED_HOSTS", "indravo.indpns.com,localhost,127.0.0.1").split(",") if h.strip()]
if os.getenv("RENDER_EXTERNAL_HOSTNAME"):
    ALLOWED_HOSTS.append(os.environ["RENDER_EXTERNAL_HOSTNAME"])
CSRF_TRUSTED_ORIGINS = [f"https://{h}" for h in ALLOWED_HOSTS]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "chat",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "chat.i18n.LanguageMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [BASE_DIR / "templates"],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
        "chat.i18n.context",
        "chat.context.shell",
    ]},
}]

# Neon : coller l'URL de connexion dans DATABASE_URL
DATABASES = {"default": dj_database_url.config(
    default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}",
    conn_health_checks=True,
)}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "fr-fr"
TIME_ZONE = "America/Santo_Domingo"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "home"
LOGOUT_REDIRECT_URL = "login"

if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = True
    SECURE_REDIRECT_EXEMPT = [r"^health/$"]
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 3600

LLM_API_URL = os.getenv("LLM_API_URL", "")
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_MODEL = os.getenv("LLM_MODEL", "")
# Limites d'utilisation (messages), sur 5 heures et par semaine
_pro_5h = int(os.getenv("PRO_5H_LIMIT", "100"))
_pro_week = int(os.getenv("PRO_WEEK_LIMIT", "1000"))
PLANS = {
    "free": {"name": "Free", "h": int(os.getenv("FREE_5H_LIMIT", "20")), "w": int(os.getenv("FREE_WEEK_LIMIT", "150"))},
    "pro": {"name": "Pro", "h": _pro_5h, "w": _pro_week},
    "max": {"name": "Max", "h": _pro_5h * 5, "w": _pro_week * 5},
    "ultra": {"name": "Ultra", "h": None, "w": _pro_week * 10},
}
# plafond quotidien de tous les comptes gratuits réunis
GLOBAL_DAILY_LIMIT = int(os.getenv("GLOBAL_DAILY_LIMIT", "500"))

# Fichiers, images et voix
LLM_VISION_MODEL = os.getenv("LLM_VISION_MODEL", "").strip()
LLM_TRANSCRIBE_MODEL = os.getenv("LLM_TRANSCRIBE_MODEL", "whisper-large-v3-turbo").strip()
LLM_TRANSCRIBE_URL = os.getenv("LLM_TRANSCRIBE_URL", "").strip()
# à augmenter avec une API payante (le gratuit limite les tokens par minute)
MAX_FILE_CHARS = int(os.getenv("MAX_FILE_CHARS", "20000"))
HISTORY_CHARS = int(os.getenv("HISTORY_CHARS", "24000"))
MAX_IMAGES = int(os.getenv("MAX_IMAGES", "2"))
DATA_UPLOAD_MAX_MEMORY_SIZE = 8_000_000

# Connexion Google (facultative)
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET", "")
GOOGLE_REDIRECT_URI = os.getenv("GOOGLE_REDIRECT_URI", "")

# E-mails : voir chat/mailer.py
EMAIL_BACKEND = "chat.mailer.Backend"
DEFAULT_FROM_EMAIL = os.getenv("MAIL_FROM", "Indravo <no-reply@indpns.com>")
EMAIL_VERIFICATION = os.getenv("EMAIL_SIGNUP_REQUIRE_VERIFICATION", "1") != "0"

# Paiements Tranzak
TRANZAK_API_KEY = os.getenv("TRANZAK_API_KEY", "").strip()
TRANZAK_WEBHOOK_SECRET = os.getenv("TRANZAK_WEBHOOK_SECRET", "").strip()
TRANZAK_METHODS = [m for m in ("card", "moncash", "natcash")
                   if m in os.getenv("TRANZAK_ENABLED_METHODS", "").lower().replace(" ", "").split(",")]
TRANZAK_BASE_URL = os.getenv("TRANZAK_BASE_URL", "https://tranzak.co/api/gateway/v1").rstrip("/")
OFFERS = {
    "pro": {"tier": "pro", "name": "Pro", "price": os.getenv("PRO_PRICE_USD", "20.00"), "days": 30},
    "pro_year": {"tier": "pro", "name": "Pro annuel", "price": os.getenv("PRO_YEAR_PRICE_USD", "200.00"), "days": 365},
    "max": {"tier": "max", "name": "Max", "price": os.getenv("MAX_PRICE_USD", "100.00"), "days": 30},
    "ultra": {"tier": "ultra", "name": "Ultra", "price": os.getenv("ULTRA_PRICE_USD", "200.00"), "days": 30},
}
