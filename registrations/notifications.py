"""Persist inside the business transaction, deliver only after its commit.

Failed messages need an explicit retry. A crashed `sending` message must be
reconciled with the provider before retrying; network delivery is not exactly-once.
"""
from django.db import transaction
from django.db.models import F
from django.conf import settings
from django.utils import timezone
from urllib.parse import urljoin, urlparse

from .mobile import normalize_mobile
from .models import RegistrationNotification
from .otp_providers import get_provider

# One canonical set of user-facing notification templates is used by the
# outbox and all registration/payment events.
TEXTS = {
    'free_confirmed': 'مسجدالمهدی (عج)\nثبت‌نام شما در «{program}» با موفقیت نهایی شد.\nمشتاق دیدار شما هستیم.\nکد پیگیری: {code}',
    'paid_created': 'مسجدالمهدی (عج)\nدرخواست ثبت‌نام شما در «{program}» ثبت شد.\nبرای نهایی شدن ثبت‌نام، پرداخت و رسید کارت‌به‌کارت را در صورت انتخاب این روش تکمیل کنید.\nکد پیگیری: {code}',
    'awaiting_initial_approval': 'مسجدالمهدی (عج)\nدرخواست ثبت‌نام شما در «{program}» ثبت شد و در انتظار بررسی اولیه است.\nکد پیگیری: {code}',
    'initial_approved': 'مسجدالمهدی (عج)\nثبت‌نام شما در «{program}» تأیید اولیه شد.\nلطفاً در مهلت تعیین‌شده، از طریق سایت پرداخت را تکمیل کنید.\nکد پیگیری: {code}',
    'receipt_received': 'مسجدالمهدی (عج)\nرسید پرداخت شما برای «{program}» دریافت شد و در انتظار بررسی است.\nنتیجه پس از بررسی اعلام خواهد شد.\nکد پیگیری: {code}',
    'approved': 'مسجدالمهدی (عج)\nثبت‌نام شما در «{program}» با موفقیت نهایی شد.\nمشتاق دیدار شما هستیم.\nکد پیگیری: {code}',
    'correct_receipt': 'مسجدالمهدی (عج)\nرسید پرداخت شما برای «{program}» نیازمند اصلاح است.\nلطفاً برای مشاهده توضیحات و ارسال رسید جدید به سایت مراجعه کنید.\nکد پیگیری: {code}',
    'correct_information': 'مسجدالمهدی (عج)\nاطلاعات ثبت‌نام شما در «{program}» نیازمند اصلاح است.\nلطفاً توضیحات اعلام‌شده را مشاهده و اطلاعات خود را تکمیل کنید.\nکد پیگیری: {code}',
    'rejected': 'مسجدالمهدی (عج)\nدرخواست ثبت‌نام شما در «{program}» تأیید نشد.\nبرای مشاهده توضیحات به صفحه پیگیری مراجعه کنید.\nکد پیگیری: {code}',
    'cancelled': 'مسجدالمهدی (عج)\nثبت‌نام شما در «{program}» لغو شد.\nکد پیگیری: {code}',
    'payment_expired': 'مسجدالمهدی (عج)\nمهلت پرداخت هزینه ثبت‌نام در «{program}» به پایان رسید و ثبت‌نام شما نهایی نشد.\nکد پیگیری: {code}',
    'initial_expired': 'مسجدالمهدی (عج)\nمهلت بررسی اولیه ثبت‌نام برای «{program}» به پایان رسید.\nبرای اطلاع از وضعیت به صفحه پیگیری مراجعه کنید.\nکد پیگیری: {code}',
}


def public_tracking_url():
    base = getattr(settings, 'PUBLIC_BASE_URL', '')
    parsed = urlparse(base)
    if parsed.scheme != 'https' or not parsed.netloc:
        return ''
    return urljoin(base.rstrip('/') + '/', 'track/')


def notification_text(registration, kind):
    text = TEXTS[kind].format(program=registration.program.title, code=registration.tracking_code)
    if kind == 'initial_approved':
        url = public_tracking_url()
        if url:
            text += f'\nپیگیری و ادامه: {url}'
    return text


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
    # CAS claims delivery across workers, without holding a DB transaction over I/O.
    if not RegistrationNotification.objects.filter(pk=pk,status__in=allowed,attempts__lt=3).update(status='sending',attempts=F('attempts')+1):
        return False
    row=RegistrationNotification.objects.get(pk=pk)
    try:
        get_provider().send_message(mobile=row.mobile,text=row.text,event_id=f'registration-message-{row.pk}')
    except Exception:
        RegistrationNotification.objects.filter(pk=pk,status='sending').update(status='failed',error_code='provider_unavailable')
        return False
    RegistrationNotification.objects.filter(pk=pk,status='sending').update(status='sent',sent_at=timezone.now(),error_code='')
    return True
