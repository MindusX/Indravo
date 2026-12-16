from django.contrib import admin

from .models import Payment, Usage

# Les conversations sont volontairement absentes de l'admin (vie privée).
admin.site.register(Usage, list_display=["user", "day", "count"])


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ["reference", "user", "plan", "amount", "currency", "method", "status", "created"]
    list_filter = ["status", "plan"]
    exclude = ["client_secret"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
