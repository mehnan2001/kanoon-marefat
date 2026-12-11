from django.contrib import admin, messages
from django.urls import reverse
from django.utils.html import format_html
from rest_framework.exceptions import ValidationError

from .models import Payment, PaymentConfiguration
from .services import review_payment


@admin.register(PaymentConfiguration)
class PaymentConfigurationAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return not PaymentConfiguration.objects.exists() and super().has_add_permission(request)

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ['id', 'registration', 'method', 'amount', 'status', 'created_at']
    list_filter = ['status', 'method']
    search_fields = ['registration__full_name', 'registration__phone', 'reference']
    readonly_fields = ['registration', 'method', 'amount', 'receipt_download', 'reference', 'paid_at', 'status',
                       'reviewed_by', 'reviewed_at', 'created_at', 'updated_at', 'gateway', 'authority',
                       'bale_payload', 'bale_invoice_id', 'external_transaction_id', 'expires_at', 'error_code', 'provider_data',
                       'bale_notification_status', 'bale_notification_attempts', 'bale_notification_error', 'bale_notified_at', 'sms_notification_status']
    fields = readonly_fields + ['review_note']
    actions = ['approve_payments', 'reject_payments']

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.display(description='رسید')
    def receipt_download(self, obj):
        if obj.receipt:
            return format_html('<a href="{}">دانلود رسید</a>', reverse('payment-receipt', kwargs={'pk': obj.pk}))
        return '—'

    def _review(self, request, queryset, approve):
        for payment in queryset:
            try:
                review_payment(payment_id=payment.pk, reviewer=request.user, approve=approve, note=payment.review_note)
            except ValidationError as exc:
                self.message_user(request, str(exc.detail), level=messages.ERROR)

    @admin.action(description='تأیید رسید و قطعی‌کردن ثبت‌نام')
    def approve_payments(self, request, queryset):
        self._review(request, queryset, True)

    @admin.action(description='رد رسید (امکان ارسال مجدد برای کاربر)')
    def reject_payments(self, request, queryset):
        self._review(request, queryset, False)
