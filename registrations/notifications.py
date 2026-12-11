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

TEXTS={
    'initial_approved':'تأیید اولیه ثبت‌نام شما انجام شد.\nکد پیگیری: {code}\nلطفاً در مهلت مقرر پرداخت و ارسال رسید را انجام دهید.',
    'paid_created':'درخواست ثبت‌نام شما ثبت شد.\nکد پیگیری: {code}\nبرای تکمیل ثبت‌نام، هزینه برنامه را پرداخت و رسید را ارسال کنید.',
    'free_confirmed':'ثبت‌نام شما با موفقیت تأیید شد.\nکد پیگیری: {code}',
    'receipt_received':'رسید پرداخت شما دریافت شد.\nکد پیگیری: {code}\nلطفاً منتظر بررسی مسئول کانون باشید.',
    'approved':'ثبت‌نام شما تأیید شد.\nکد پیگیری: {code}',
    'correct_receipt':'رسید پرداخت شما نیازمند اصلاح است.\nکد پیگیری: {code}\nبرای مشاهده توضیحات و ارسال رسید جدید به بخش پیگیری ثبت‌نام مراجعه کنید.',
    'correct_information':'اطلاعات ثبت‌نام شما نیازمند اصلاح است.\nکد پیگیری: {code}\nبرای مشاهده توضیحات و اصلاح اطلاعات به بخش پیگیری ثبت‌نام مراجعه کنید.',
    'rejected':'درخواست ثبت‌نام شما رد شد.\nکد پیگیری: {code}\nدلیل را در صفحه پیگیری ثبت‌نام مشاهده کنید.',
    'cancelled':'ثبت‌نام شما لغو شد.\nکد پیگیری: {code}',
}

TEXTS.update({
    'awaiting_initial_approval': 'درخواست ثبت‌نام شما در انتظار بررسی اولیه مسجد است.\nکد پیگیری: {code}',
    'initial_expired': 'مهلت بررسی اولیه ثبت‌نام شما به پایان رسید.\nکد پیگیری: {code}',
    'payment_expired': 'مهلت پرداخت و ارسال رسید ثبت‌نام شما به پایان رسید.\nکد پیگیری: {code}',
})

# Final, user-approved notification copy. Each entry is complete so the
# common prefix cannot duplicate the program name or tracking code.
TEXTS = {
    'free_confirmed': 'مسجدالمهدی\nثبت‌نام شما در «{program}» با موفقیت نهایی شد.\nکد پیگیری: {code}',
    'paid_created': 'مسجدالمهدی\nدرخواست ثبت‌نام شما در «{program}» ثبت شد.\nبرای تکمیل ثبت‌نام، هزینه را پرداخت و رسید را ارسال کنید.\nکد پیگیری: {code}',
    'awaiting_initial_approval': 'مسجدالمهدی\nدرخواست ثبت‌نام شما در «{program}» ثبت شد و در انتظار بررسی اولیه است.\nکد پیگیری: {code}',
    'initial_approved': 'مسجدالمهدی\nثبت‌نام شما در «{program}» تأیید اولیه شد.\nتا ۲۴ ساعت آینده، هزینه را پرداخت و رسید را در سایت ارسال کنید.\nکد پیگیری: {code}',
    'receipt_received': 'مسجدالمهدی\nرسید پرداخت شما برای «{program}» دریافت شد و در انتظار بررسی است.\nکد پیگیری: {code}',
    'approved': 'مسجدالمهدی\nثبت‌نام شما در «{program}» تأیید و نهایی شد.\nکد پیگیری: {code}',
    'correct_receipt': 'مسجدالمهدی\nرسید پرداخت شما برای «{program}» نیازمند اصلاح است.\nلطفاً برای مشاهده توضیحات و ارسال رسید جدید به بخش پیگیری مراجعه کنید.\nکد پیگیری: {code}',
    'correct_information': 'مسجدالمهدی\nاطلاعات ثبت‌نام شما در «{program}» نیازمند اصلاح است.\nلطفاً برای مشاهده توضیحات و انجام اصلاحات به بخش پیگیری مراجعه کنید.\nکد پیگیری: {code}',
    'rejected': 'مسجدالمهدی\nدرخواست ثبت‌نام شما در «{program}» تأیید نشد.\nبرای مشاهده دلیل به بخش پیگیری ثبت‌نام مراجعه کنید.\nکد پیگیری: {code}',
    'cancelled': 'مسجدالمهدی\nثبت‌نام شما در «{program}» لغو شد.\nبرای مشاهده جزئیات به بخش پیگیری ثبت‌نام مراجعه کنید.\nکد پیگیری: {code}',
    'payment_expired': 'مسجدالمهدی\nمهلت پرداخت و ارسال رسید برای «{program}» به پایان رسید.\nبه همین دلیل درخواست ثبت‌نام شما لغو شد.\nکد پیگیری: {code}',
    # Historical only: no current code path creates this event.
    'initial_expired': 'مسجدالمهدی\nمهلت بررسی اولیه ثبت‌نام برای «{program}» به پایان رسید.\nکد پیگیری: {code}',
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
