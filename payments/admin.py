from django.contrib import admin

from payments.models import Payment


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = (
        "borrowing",
        "type",
        "status",
        "money_to_pay",
        "created_at",
    )
    list_filter = ("type", "status")
    search_fields = ("borrowing__user__email", "session_id")
    readonly_fields = ("session_id", "session_url", "created_at")
