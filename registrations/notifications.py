"""Persist inside the business transaction, deliver only after its commit.

Failed messages need an explicit retry. A crashed `sending` message must be
reconciled with the provider before retrying; network delivery is not exactly-once.
"""
from django.db import transaction
from django.db.models import F, Q
from django.conf import settings
from django.utils import timezone
from datetime import timedelta
from math import ceil
from urllib.parse import urljoin, urlparse

from .mobile import normalize_mobile
from .models import RegistrationNotification
from .otp_providers import get_provider, OTPUnavailable, SMSDeliveryPermanent, SMSDeliveryUnknown

# One canonical set of user-facing notification templates is used by the
# outbox and all registration/payment events.
TEXTS = {
    'free_confirmed': 'مسجدالمهدی (عج)\nثبت‌نام شما در «{program}» با موفقیت نهایی شد.\nمشتاق دیدار شما هستیم.\nکد پیگیری: {code}',
    'paid_created': 'مسجدالمهدی (عج)\nدرخواست ثبت‌نام شما در «{program}» ثبت شد.\nمبلغ قابل پرداخت: {amount} تومان\nکد پیگیری: {code}\nحداکثر {payment_deadline_hours} ساعت فرصت دارید هزینه ثبت‌نام را پرداخت کنید.\nدر صورت عدم پرداخت در مهلت مقرر، ثبت‌نام شما لغو و ظرفیت آزاد خواهد شد.\nبرای پرداخت به سایت مسجد، بخش «پیگیری ثبت‌نام» مراجعه کنید.',
    'awaiting_initial_approval': 'مسجدالمهدی (عج)\nدرخواست ثبت‌نام شما در «{program}» ثبت شد و در انتظار بررسی اولیه است.\nکد پیگیری: {code}',
    'initial_approved': 'مسجدالمهدی (عج)\nثبت‌نام شما در «{program}» تأیید اولیه شد.\nمبلغ قابل پرداخت: {amount} تومان\nکد پیگیری: {code}\nحداکثر {payment_deadline_hours} ساعت فرصت دارید هزینه ثبت‌نام را پرداخت کنید.\nبرای پرداخت به سایت مسجد، بخش «پیگیری ثبت‌نام» مراجعه کنید.\nدر صورت عدم پرداخت در مهلت مقرر، ثبت‌نام شما لغو و ظرفیت آزاد خواهد شد.',
    'receipt_received': 'مسجدالمهدی (عج)\nرسید پرداخت شما برای «{program}» دریافت شد و در انتظار بررسی است.\nنتیجه پس از بررسی اعلام خواهد شد.\nکد پیگیری: {code}',
    'approved': 'مسجدالمهدی (عج)\nثبت‌نام شما در «{program}» با موفقیت نهایی شد.\nمشتاق دیدار شما هستیم.\nکد پیگیری: {code}',
    'correct_receipt': 'مسجدالمهدی (عج)\nرسید پرداخت شما برای «{program}» نیازمند اصلاح است.\nبه سایت مسجد، بخش «پیگیری ثبت‌نام» مراجعه کنید.\nکد پیگیری: {code}',
    'correct_information': 'مسجدالمهدی (عج)\nاطلاعات ثبت‌نام شما در «{program}» نیازمند اصلاح است.\nبه سایت مسجد، بخش «پیگیری ثبت‌نام» مراجعه کنید.\nکد پیگیری: {code}',
    'rejected': 'مسجدالمهدی (عج)\nدرخواست ثبت‌نام شما در «{program}» تأیید نشد.\nبه سایت مسجد، بخش «پیگیری ثبت‌نام» مراجعه کنید.\nکد پیگیری: {code}',
    'cancelled': 'مسجدالمهدی (عج)\nثبت‌نام شما در «{program}» لغو شد.\nکد پیگیری: {code}',
    'payment_reminder': 'مسجدالمهدی (عج)\nیادآوری تکمیل ثبت‌نام «{program}»\nتنها {remaining_hours} ساعت تا پایان مهلت پرداخت باقی مانده است.\nمبلغ: {amount} تومان\nکد پیگیری: {code}\nدر صورت عدم پرداخت، ثبت‌نام شما لغو و ظرفیت آزاد خواهد شد.\nبرای پرداخت به سایت مسجد، بخش «پیگیری ثبت‌نام» مراجعه کنید.',
    'payment_expired': 'مسجدالمهدی (عج)\nمهلت پرداخت هزینه ثبت‌نام شما در «{program}» به پایان رسید.\nبه دلیل عدم پرداخت در مهلت مقرر، ثبت‌نام شما لغو و ظرفیت آزاد شد.\nکد پیگیری: {code}',
    'initial_expired': 'مسجدالمهدی (عج)\nمهلت بررسی اولیه ثبت‌نام برای «{program}» به پایان رسید.\nبرای اطلاع از وضعیت به صفحه پیگیری مراجعه کنید.\nکد پیگیری: {code}',
}


def public_tracking_url():
    base = getattr(settings, 'PUBLIC_BASE_URL', '')
    parsed = urlparse(base)
    if parsed.scheme != 'https' or not parsed.netloc:
        return ''
    return urljoin(base.rstrip('/') + '/', 'track/')


def notification_text(registration, kind):
    context={'program':registration.program.title,'code':registration.tracking_code,
             'amount':format_amount(registration.amount),'payment_deadline_hours':getattr(settings,'REGISTRATION_PAYMENT_DEADLINE_HOURS',24)}
    deadline=getattr(registration,'payment_deadline',None)
    if deadline and getattr(registration,'initial_approved_at',None):
        context['payment_deadline_hours']=max(1,ceil((deadline-registration.initial_approved_at).total_seconds()/3600))
    if kind == 'payment_reminder':
        context['remaining_hours']=max(1,ceil(max(0,(deadline-timezone.now()).total_seconds())/3600)) if deadline else 0
    return TEXTS[kind].format(**context)


def format_amount(value):
    return f'{int(value):,}'.translate(str.maketrans('0123456789,','۰۱۲۳۴۵۶۷۸۹٬'))


def approval_key(registration):
    # Payment review and registration review can approve in the same transaction.
    # They share a key; a later resubmission starts a distinct review cycle.
    resubmission=next((item.get('at') for item in reversed(registration.review_history) if item.get('action')=='resubmit'),None)
    return 'approved:'+(resubmission or 'initial')


def queue_notification(registration,event_key,kind,text_override=None):
    try: mobile=normalize_mobile(registration.phone)
    except ValueError: mobile=''
    row,created=RegistrationNotification.objects.get_or_create(registration=registration,event_key=event_key,
        defaults={'kind':kind,'mobile':mobile,'text':text_override or notification_text(registration, kind),
                  'status':'pending' if mobile else 'skipped','error_code':'' if mobile else 'invalid_mobile'})
    if created and mobile:
        transaction.on_commit(lambda:deliver(row.pk),robust=True)
    return row


def deliver(pk,*,retry=False):
    allowed=['failed'] if retry else ['pending']
    now=timezone.now()
    if retry:
        retryable=['provider_unavailable']
        if not RegistrationNotification.objects.filter(pk=pk,status='failed',error_code__in=retryable,
                attempts__lt=getattr(settings,'REGISTRATION_NOTIFICATION_MAX_ATTEMPTS',3),
                ).filter(Q(last_attempt_at__isnull=True)|Q(last_attempt_at__lte=now-timedelta(seconds=getattr(settings,'REGISTRATION_NOTIFICATION_RETRY_DELAY_SECONDS',300)))).exists():
            return False
    # CAS claims delivery across workers, without holding a DB transaction over I/O.
    if not RegistrationNotification.objects.filter(pk=pk,status__in=allowed,
            attempts__lt=getattr(settings,'REGISTRATION_NOTIFICATION_MAX_ATTEMPTS',3)).update(
                status='sending',attempts=F('attempts')+1,last_attempt_at=now):
        return False
    row=RegistrationNotification.objects.get(pk=pk)
    if not notification_is_current(row):
        RegistrationNotification.objects.filter(pk=pk,status='sending').update(status='skipped',error_code='stale_notification')
        return False
    try:
        get_provider().send_message(mobile=row.mobile,text=row.text,event_id=f'registration-message-{row.pk}')
    except SMSDeliveryPermanent:
        RegistrationNotification.objects.filter(pk=pk,status='sending').update(status='failed',error_code='permanent_provider_error')
        return False
    except SMSDeliveryUnknown:
        RegistrationNotification.objects.filter(pk=pk,status='sending').update(status='failed',error_code='unknown_provider_status')
        return False
    except OTPUnavailable:
        RegistrationNotification.objects.filter(pk=pk,status='sending').update(status='failed',error_code='permanent_provider_error')
        return False
    except Exception:
        RegistrationNotification.objects.filter(pk=pk,status='sending').update(status='failed',error_code='provider_unavailable')
        return False
    RegistrationNotification.objects.filter(pk=pk,status='sending').update(status='sent',sent_at=timezone.now(),error_code='')
    return True


def notification_is_current(row):
    if row.kind not in {'paid_created','initial_approved','payment_reminder'}:
        return True
    from payments.models import Payment
    registration=row.registration
    if registration.status != registration.Status.AWAITING_PAYMENT or registration.amount <= 0:
        return False
    required={'paid_created': {''}, 'initial_approved': {'awaiting_receipt'}, 'payment_reminder': {'','awaiting_receipt'}}[row.kind]
    if registration.review_state not in required or (registration.payment_deadline and registration.payment_deadline <= timezone.now()):
        return False
    if registration.payments.filter(status=Payment.Status.APPROVED).exists():
        return False
    return not registration.payments.filter(status=Payment.Status.PENDING).filter(
        Q(method=Payment.Method.CARD) | Q(method=Payment.Method.BALE, external_transaction_id__gt='')).exists()
