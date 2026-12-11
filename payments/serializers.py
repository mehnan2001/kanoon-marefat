from django.core.exceptions import ValidationError as DjangoValidationError
from django.urls import reverse
from django.utils import timezone
from rest_framework import serializers

from core.validators import validate_upload
from registrations.models import Registration
from .models import Payment, PaymentConfiguration


class PaymentConfigurationSerializer(serializers.ModelSerializer):
    class Meta:
        model = PaymentConfiguration
        fields = ['card_enabled', 'card_number', 'card_holder', 'bank_name', 'instructions', 'bale_enabled', 'bale_test_mode', 'bale_username']

    def validate(self, attrs):
        values = {field: attrs.get(field, getattr(self.instance, field, None)) for field in self.Meta.fields}
        try:
            PaymentConfiguration(**values).clean()
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages)
        return attrs


class ReceiptSubmitSerializer(serializers.Serializer):
    registration = serializers.PrimaryKeyRelatedField(queryset=Registration.objects.all())
    receipt = serializers.FileField(validators=[validate_upload])
    reference = serializers.CharField(max_length=100, required=False, allow_blank=True)
    paid_at = serializers.DateTimeField(required=False, allow_null=True)

    def validate_paid_at(self, value):
        if value and value > timezone.now():
            raise serializers.ValidationError('زمان پرداخت نمی‌تواند در آینده باشد.')
        return value


class PaymentSerializer(serializers.ModelSerializer):
    receipt_url = serializers.SerializerMethodField()
    full_name = serializers.CharField(source='registration.full_name', read_only=True)
    program_title = serializers.CharField(source='registration.program.title', read_only=True)

    class Meta:
        model = Payment
        fields = ['id', 'registration', 'full_name', 'program_title', 'method', 'amount', 'receipt_url', 'reference', 'paid_at',
                  'status', 'review_note', 'reviewed_at', 'created_at', 'bale_invoice_id', 'external_transaction_id', 'expires_at', 'error_code',
                  'bale_notification_status', 'bale_notification_attempts', 'bale_notification_error', 'bale_notified_at', 'sms_notification_status']
        read_only_fields = fields

    def get_receipt_url(self, obj) -> str | None:
        if not obj.receipt:
            return None
        return self.context['request'].build_absolute_uri(reverse('payment-receipt', kwargs={'pk': obj.pk}))


class ReviewSerializer(serializers.Serializer):
    approve = serializers.BooleanField()
    note = serializers.CharField(required=False, allow_blank=True, max_length=2000)

    def validate(self,attrs):
        if not attrs['approve'] and not attrs.get('note','').strip():
            raise serializers.ValidationError({'note':'دلیل درخواست اصلاح رسید الزامی است.'})
        return attrs


class OnlineStartSerializer(serializers.Serializer):
    registration = serializers.PrimaryKeyRelatedField(queryset=Registration.objects.all())
    guest_grant = serializers.CharField(required=False, allow_blank=True, write_only=True)


class BaleGuestStartSerializer(serializers.Serializer):
    guest_grant = serializers.CharField()
