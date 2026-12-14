import secrets
import uuid

from django.conf import settings
from django.db import models, transaction, IntegrityError
from django.core.validators import RegexValidator

from core.models import TimestampedModel
from core.storage import private_storage, private_upload_path
from core.validators import validate_upload


def new_tracking_token():
    # Historical migration callable only; current registrations never use it.
    return secrets.token_urlsafe(32)


def new_tracking_code():
    return f'{secrets.randbelow(10**10):010d}'


class Registration(TimestampedModel):
    participant_key=models.CharField(max_length=64,null=True,blank=True,editable=False)
    submission_key=models.CharField(max_length=64,null=True,blank=True,unique=True,editable=False)
    submission_fingerprint=models.CharField(max_length=64,blank=True,default="",editable=False)
    tracking_code=models.CharField(max_length=10,unique=True,default=new_tracking_code,editable=False,validators=[RegexValidator(r'^[0-9]{10}$')])
    tracking_access_version=models.PositiveIntegerField(default=0,editable=False)

    def save(self,*args,**kwargs):
        if not self._state.adding: return super().save(*args,**kwargs)
        for _ in range(20):
            self.tracking_code=self.tracking_code or new_tracking_code()
            try:
                with transaction.atomic(): return super().save(*args,**kwargs)
            except IntegrityError:
                if not type(self).objects.filter(tracking_code=self.tracking_code).exists(): raise
                self.tracking_code=None
        raise RuntimeError('Unable to allocate a unique registration code.')
    review_state = models.CharField(max_length=32,blank=True,default='',choices=[('','قبلی'),('awaiting_initial_approval','در انتظار تأیید اولیه'),('awaiting_receipt','در انتظار رسید'),('awaiting_review','در انتظار بررسی'),('needs_correction','نیازمند اصلاح'),('approved','تأییدشده'),('rejected','ردشده'),('expired_initial','منقضی؛ بدون تأیید اولیه'),('expired_payment','منقضی؛ بدون رسید')])
    public_message = models.TextField(blank=True,default='')
    correction_scopes = models.JSONField(default=list,blank=True)
    review_history = models.JSONField(default=list,blank=True,editable=False)
    eligibility_snapshot = models.JSONField(default=dict,blank=True,editable=False)
    registration_group = models.CharField('گروه ثبت‌نام', max_length=10, blank=True, default='', choices=[('women','خانم‌ها'),('men','آقایان')])
    class Status(models.TextChoices):
        AWAITING_PAYMENT = 'awaiting_payment', 'در انتظار پرداخت'
        CONFIRMED = 'confirmed', 'قطعی'
        CANCELLED = 'cancelled', 'لغوشده'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    program = models.ForeignKey('programs.Program', on_delete=models.PROTECT, related_name='registrations', verbose_name='کلاس یا اردو')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='registrations')
    full_name = models.CharField('نام ثبت‌نام‌کننده', max_length=200)
    phone = models.CharField('شماره تماس', max_length=20)
    email = models.EmailField('ایمیل', blank=True)
    answers = models.JSONField('پاسخ‌ها', default=dict)
    form_snapshot = models.JSONField('ساختار فرم هنگام ثبت‌نام', default=list)
    amount = models.DecimalField('مبلغ به تومان هنگام ثبت‌نام', max_digits=12, decimal_places=0)
    status = models.CharField('وضعیت', max_length=20, choices=Status.choices)
    initial_approval_deadline = models.DateTimeField(null=True, blank=True, editable=False)
    payment_deadline = models.DateTimeField(null=True, blank=True, editable=False)
    initial_approved_at = models.DateTimeField(null=True, blank=True, editable=False)
    expired_at = models.DateTimeField(null=True, blank=True, editable=False)

    class Meta:
        constraints=[models.UniqueConstraint(fields=['program','participant_key'],condition=~models.Q(status='cancelled') & models.Q(participant_key__isnull=False),name='unique_active_program_participant')]
        ordering = ['-created_at', 'id']
        verbose_name = 'ثبت‌نام'
        verbose_name_plural = 'ثبت‌نام‌ها'

    def __str__(self):
        return f'{self.full_name} — {self.program}'


class Attachment(models.Model):
    registration = models.ForeignKey(Registration, on_delete=models.CASCADE, related_name='attachments')
    field_key = models.CharField(max_length=50)
    file = models.FileField(storage=private_storage, upload_to=private_upload_path, validators=[validate_upload])
    original_name = models.CharField(max_length=255)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['registration', 'field_key'], name='unique_registration_attachment')]


class OTPChallenge(models.Model):
    id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    registration=models.ForeignKey(Registration,null=True,on_delete=models.CASCADE,related_name='otp_challenges')
    mobile_digest=models.CharField(max_length=64,db_index=True)
    ip_digest=models.CharField(max_length=64,db_index=True)
    scope_digest=models.CharField(max_length=64,db_index=True)
    code_hash=models.CharField(max_length=64)
    created_at=models.DateTimeField(auto_now_add=True,db_index=True)
    expires_at=models.DateTimeField()
    attempts=models.PositiveSmallIntegerField(default=0)
    consumed_at=models.DateTimeField(null=True)
    invalidated_at=models.DateTimeField(null=True)


class RegistrationNotification(models.Model):
    """Small transactional outbox; never contains OTPs or private form answers."""
    registration=models.ForeignKey(Registration,on_delete=models.CASCADE,related_name='notifications')
    event_key=models.CharField(max_length=100)
    kind=models.CharField(max_length=32)
    mobile=models.CharField(max_length=20,blank=True)
    text=models.TextField()
    status=models.CharField(max_length=16,default='pending',choices=[('pending','در انتظار ارسال'),('sending','در حال ارسال'),('sent','ارسال‌شده'),('failed','ارسال ناموفق'),('skipped','شماره نامعتبر')])
    attempts=models.PositiveSmallIntegerField(default=0)
    last_attempt_at=models.DateTimeField(null=True,blank=True)
    error_code=models.CharField(max_length=40,blank=True)
    created_at=models.DateTimeField(auto_now_add=True)
    sent_at=models.DateTimeField(null=True)

    class Meta:
        constraints=[models.UniqueConstraint(fields=['registration','event_key'],name='unique_registration_notification')]
