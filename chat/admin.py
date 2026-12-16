from django.contrib import admin

from .models import Usage

# Les conversations sont volontairement absentes de l'admin (vie privée).
admin.site.register(Usage, list_display=["user", "day", "count"])
