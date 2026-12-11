from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models
from django.db.models import Q

from core.models import TimestampedModel
from core.storage import private_storage, private_upload_path
from core.validators import validate_upload


class PaymentConfiguration(models.Model):
    bale_enabled = models.BooleanField(default=False)
    bale_test_mode = models.BooleanField(default=True)
    bale_username = models.CharField(max_length=100, blank=True)
    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    card_enabled = models.BooleanField('کارت‌به‌کارت فعال است', default=False)
    card_number = models.CharField('شماره کارت مقصد', max_length=16, blank=True, validators=[RegexValidator(r'^[0-9]{16}$', 'شماره کارت باید ۱۶ رقم باشد.')])
    card_holder = models.CharField('نام صاحب کارت', max_length=150, blank=True)
    bank_name = models.CharField('نام بانک', max_length=100, blank=True)
    instructions = models.TextField('راهنمای پرداخت', blank=True)

    class Meta:
        verbose_name = 'تنظیمات پرداخت'
        verbose_name_plural = 'تنظیمات پرداخت'

    def clean(self):
        if self.card_enabled and (not self.card_number or not self.card_holder):
            raise ValidationError('برای فعال‌کردن کارت‌به‌کارت شماره کارت و صاحب کارت لازم است.')

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    def __str__(self):
        return 'تنظیمات پرداخت'


class Payment(TimestampedModel):
    class Method(models.TextChoices):
        CARD = 'card', 'کارت‌به‌کارت'
        ONLINE = 'online', 'درگاه آنلاین'

        BALE = 'bale', 'Bale'

    class Status(models.TextChoices):
        PENDING = 'pending', 'در انتظار بررسی'
        APPROVED = 'approved', 'تأییدشده'
        REJECTED = 'rejected', 'ردشده'

    registration = models.ForeignKey('registrations.Registration', on_delete=models.PROTECT, related_name='payments', verbose_name='ثبت‌نام')
    method = models.CharField('روش', max_length=10, choices=Method.choices, default=Method.CARD)
    amount = models.DecimalField('مبلغ به تومان', max_digits=12, decimal_places=0)
    receipt = models.FileField('رسید', storage=private_storage, upload_to=private_upload_path, blank=True, validators=[validate_upload])
    reference = models.CharField('شماره پیگیری بانکی', max_length=100, blank=True)
    paid_at = models.DateTimeField('زمان پرداخت اعلام‌شده', null=True, blank=True)
    status = models.CharField('وضعیت', max_length=10, choices=Status.choices, default=Status.PENDING)
    review_note = models.TextField('توضیح بررسی', blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    gateway = models.CharField(max_length=200, blank=True)
    authority = models.CharField(max_length=200, null=True, blank=True, unique=True)
    bale_payload = models.CharField(max_length=128, blank=True, unique=True, null=True)
    bale_invoice_id = models.CharField(max_length=200, blank=True)
    external_transaction_id = models.CharField(max_length=200, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    error_code = models.CharField(max_length=80, blank=True)
    provider_data = models.JSONField(default=dict, blank=True)
    bale_notification_status = models.CharField(max_length=24, default='pending', blank=True)
    bale_notification_attempts = models.PositiveSmallIntegerField(default=0)
    bale_notification_error = models.CharField(max_length=80, blank=True)
    bale_notified_at = models.DateTimeField(null=True, blank=True)
    sms_notification_status = models.CharField(max_length=24, default='pending', blank=True)

    class Meta:
        ordering = ['-created_at', '-id']
        verbose_name = 'پرداخت'
        verbose_name_plural = 'پرداخت‌ها'
        constraints = [
            models.UniqueConstraint(fields=['registration'], condition=Q(status='pending'), name='one_pending_payment_per_registration'),
            models.UniqueConstraint(fields=['registration'], condition=Q(status='approved'), name='one_approved_payment_per_registration'),
            models.CheckConstraint(condition=Q(amount__gt=0), name='payment_amount_positive'),
            models.UniqueConstraint(fields=['external_transaction_id'], condition=~Q(external_transaction_id=''), name='unique_bale_external_transaction'),
        ]

    def __str__(self):
        return f'{self.registration.full_name} — {self.get_status_display()}'
