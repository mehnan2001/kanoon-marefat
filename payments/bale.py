"""Server-side Bale wallet integration; no webhook is trusted as payment proof."""
import json
import secrets
from datetime import timedelta
from decimal import Decimal
from urllib.parse import quote
from urllib.request import Request, urlopen

from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from registrations.models import Registration
from .models import Payment, PaymentConfiguration
from .services import ensure_payable


def rial_amount(toman):
    return int(Decimal(toman) * 10)


def wallet_token(config):
    return settings.BALE_TEST_WALLET_TOKEN if config.bale_test_mode else settings.BALE_WALLET_TOKEN


def configured():
    config = PaymentConfiguration.objects.filter(pk=1, bale_enabled=True).first()
    return config if config and config.bale_username and settings.BALE_BOT_TOKEN and wallet_token(config) and settings.BALE_WEBHOOK_SECRET else None


@transaction.atomic
def create_request(registration_id):
    registration = Registration.objects.select_for_update().get(pk=registration_id)
    config = configured()
    if not config:
        raise ValidationError('پرداخت بله هنوز توسط مدیر تنظیم و فعال نشده است.')
    active = Payment.objects.filter(registration=registration, method=Payment.Method.BALE,
                                    status=Payment.Status.PENDING, expires_at__gt=timezone.now()).first()
    if active:
        ensure_payable(registration, ignore_payment_id=active.pk)
        template = settings.BALE_BOT_DEEPLINK_TEMPLATE
        return active, template.format(username=config.bale_username, payload=quote(active.bale_payload, safe=''))
    registration.payments.filter(method=Payment.Method.BALE, status=Payment.Status.PENDING).update(
        status=Payment.Status.REJECTED, error_code='expired', reviewed_at=timezone.now(), updated_at=timezone.now())
    ensure_payable(registration)
    now = timezone.now()
    payment = Payment.objects.create(registration=registration, amount=registration.amount,
        method=Payment.Method.BALE, gateway='bale', bale_payload=secrets.token_urlsafe(32),
        expires_at=now + timedelta(minutes=settings.BALE_PAYMENT_EXPIRY_MINUTES))
    template = settings.BALE_BOT_DEEPLINK_TEMPLATE
    return payment, template.format(username=config.bale_username, payload=quote(payment.bale_payload, safe=''))


def api_call(method, payload):
    body = json.dumps(payload).encode()
    request = Request(f'https://tapi.bale.ai/bot{settings.BALE_BOT_TOKEN}/{method}', data=body,
                      headers={'Content-Type': 'application/json'}, method='POST')
    with urlopen(request, timeout=settings.BALE_API_TIMEOUT) as response:
        data = json.loads(response.read())
    if not data.get('ok'):
        raise RuntimeError(f'bale_{method.lower()}_{data.get("error_code", "error")}')
    return data.get('result')


def send_message(chat_id, text):
    return api_call('sendMessage', {'chat_id': chat_id, 'text': text})


def bale_confirmation_text(payment):
    registration = payment.registration
    prefix = '[آزمایشی] ' if PaymentConfiguration.objects.filter(pk=1, bale_test_mode=True).exists() else ''
    return (f'{prefix}کانون فرهنگی مذهبی معرفت\n'
            f'پرداخت شما با موفقیت تأیید شد.\n'
            f'ثبت‌نام‌کننده: {registration.full_name or "ثبت‌نام‌کننده"}\n'
            f'برنامه: {registration.program.title}\n'
            f'مبلغ پرداخت‌شده: {payment.amount} تومان\n'
            f'کد پیگیری: {registration.tracking_code}\n'
            f'ثبت‌نام شما نهایی شد.')


def send_bale_confirmation(payment_id, retry=False):
    """Deliver the Bale confirmation after commit, with a durable CAS claim."""
    allowed = ['failed'] if retry else ['pending']
    claimed = Payment.objects.filter(pk=payment_id, method=Payment.Method.BALE,
        status=Payment.Status.APPROVED, bale_notification_status__in=allowed,
        bale_notification_attempts__lt=3).update(
            bale_notification_status='sending', bale_notification_attempts=F('bale_notification_attempts') + 1,
            bale_notification_error='')
    if not claimed:
        return False
    payment = Payment.objects.select_related('registration__program').get(pk=payment_id)
    chat_id = payment.provider_data.get('chat_id')
    if not chat_id:
        Payment.objects.filter(pk=payment_id, bale_notification_status='sending').update(
            bale_notification_status='failed', bale_notification_error='missing_chat_id')
        return False
    try:
        from registrations.notifications import public_tracking_url
        markup = None
        url = public_tracking_url()
        if url:
            markup = {'inline_keyboard': [[{'text': 'مشاهده وضعیت ثبت‌نام', 'url': url}]]}
        payload = {'chat_id': chat_id, 'text': bale_confirmation_text(payment)}
        if markup:
            payload['reply_markup'] = markup
        api_call('sendMessage', payload)
    except Exception:
        Payment.objects.filter(pk=payment_id, bale_notification_status='sending').update(
            bale_notification_status='failed', bale_notification_error='provider_unavailable')
        return False
    Payment.objects.filter(pk=payment_id, bale_notification_status='sending').update(
        bale_notification_status='sent', bale_notified_at=timezone.now(), bale_notification_error='')
    return True


def start_payload(update):
    message = update.get('message') or {}
    text = (message.get('text') or '').strip()
    if not text:
        return message, ''
    command, _, payload = text.partition(' ')
    return message, payload.strip() if command.split('@', 1)[0] == '/start' else ''


def send_invoice_for_start(update):
    message, payload = start_payload(update)
    chat_id = (message.get('chat') or {}).get('id')
    if not payload:
        send_message(chat_id, 'برای شروع پرداخت، از لینک پرداخت سایت استفاده کنید.')
        return
    payment = Payment.objects.select_related('registration__program').filter(
        bale_payload=payload, method=Payment.Method.BALE).first()
    config = configured()
    if not payment or not config or payment.status != Payment.Status.PENDING or not payment.expires_at or payment.expires_at <= timezone.now():
        send_message(chat_id, 'این درخواست پرداخت نامعتبر یا منقضی شده است. لطفاً از سایت درخواست جدیدی ایجاد کنید.')
        return
    try:
        ensure_payable(payment.registration, ignore_payment_id=payment.pk)
    except ValidationError:
        send_message(chat_id, 'این ثبت‌نام دیگر در وضعیت قابل پرداخت نیست.')
        return
    if payment.bale_invoice_id:
        send_message(chat_id, 'صورتحساب این درخواست قبلاً ارسال شده است؛ همان صورتحساب را پرداخت کنید.')
        return
    title = payment.registration.program.title[:32]
    result = api_call('sendInvoice', {'chat_id': chat_id, 'title': title,
        'description': f'پرداخت ثبت‌نام {title}'[:255], 'payload': payment.bale_payload,
        'provider_token': wallet_token(config), 'currency': 'IRR',
        'prices': [{'label': title, 'amount': rial_amount(payment.amount)}]})
    invoice_id = (result or {}).get('message_id') if isinstance(result, dict) else None
    if invoice_id is not None:
        payment.bale_invoice_id = str(invoice_id)
        payment.save(update_fields=['bale_invoice_id', 'updated_at'])
    send_message(chat_id, 'صورتحساب ارسال شد. پس از پرداخت، نتیجه به‌صورت خودکار بررسی می‌شود.')


def finalize_verified_payment(payment, inquiry, successful, message):
    tx_id = successful.get('telegram_payment_charge_id')
    if not tx_id or inquiry.get('id') != tx_id or inquiry.get('status') != 'paid':
        raise ValidationError('تراکنش بله قابل تأیید نیست.')
    if inquiry.get('amount') != rial_amount(payment.amount) or successful.get('total_amount') != rial_amount(payment.amount) or successful.get('currency') != 'IRR':
        raise ValidationError('مبلغ یا ارز تراکنش بله با درخواست مطابقت ندارد.')
    if Payment.objects.filter(external_transaction_id=tx_id).exclude(pk=payment.pk).exists():
        raise ValidationError('شناسه تراکنش بله قبلاً ثبت شده است.')
    payment.status = Payment.Status.APPROVED
    payment.external_transaction_id = tx_id
    payment.reference = successful.get('provider_payment_charge_id', '')
    payment.paid_at = timezone.now()
    payment.reviewed_at = payment.paid_at
    payment.error_code = ''
    payment.provider_data = {'successful_payment': successful, 'inquire_transaction': inquiry,
                             'user_id': (message.get('from') or {}).get('id'),
                             'chat_id': (message.get('chat') or {}).get('id') or payment.provider_data.get('chat_id')}
    payment.save(update_fields=['status', 'external_transaction_id', 'reference', 'paid_at',
                                'reviewed_at', 'error_code', 'provider_data', 'updated_at'])
    registration = payment.registration
    if registration.status == Registration.Status.AWAITING_PAYMENT:
        registration.status = Registration.Status.CONFIRMED
        registration.review_state = 'approved'
        registration.public_message = 'پرداخت بله با موفقیت تأیید شد.'
        from registrations.review import event
        event(registration, 'bale_approved', public_message=registration.public_message)
        registration.save(update_fields=['status', 'review_state', 'public_message', 'updated_at'])
        from registrations.notifications import approval_key, queue_notification
        config = PaymentConfiguration.objects.filter(pk=1).first()
        if config and config.bale_test_mode:
            payment.sms_notification_status = 'skipped_test_mode'
        else:
            queue_notification(registration, approval_key(registration), 'approved')
            payment.sms_notification_status = 'queued'
        payment.save(update_fields=['provider_data', 'sms_notification_status', 'updated_at'])
        transaction.on_commit(lambda: send_bale_confirmation(payment.pk), robust=True)


def handle_update(update):
    if 'pre_checkout_query' in update:
        query = update['pre_checkout_query']
        payment = Payment.objects.select_related('registration').filter(
            bale_payload=query.get('invoice_payload'), method=Payment.Method.BALE).first()
        valid = bool(payment and payment.status == Payment.Status.PENDING and
            payment.registration.status == Registration.Status.AWAITING_PAYMENT and
            payment.expires_at and payment.expires_at > timezone.now() and
            query.get('currency') == 'IRR' and query.get('total_amount') == rial_amount(payment.amount))
        api_call('answerPreCheckoutQuery', {'pre_checkout_query_id': query['id'], 'ok': valid,
            **({} if valid else {'error_message': 'صورتحساب منقضی یا نامعتبر است.'})})
        return
    message, payload = start_payload(update)
    if payload or (message.get('text') or '').strip().split('@', 1)[0] == '/start':
        send_invoice_for_start(update)
        return
    successful = message.get('successful_payment')
    if not successful:
        return
    payment = Payment.objects.select_related('registration').filter(
        bale_payload=successful.get('invoice_payload'), method=Payment.Method.BALE).first()
    if not payment:
        return
    with transaction.atomic():
        payment = Payment.objects.select_for_update().select_related('registration').get(pk=payment.pk)
        if payment.status == Payment.Status.APPROVED:
            return
        payment.provider_data = {'successful_payment': successful, 'user_id': (message.get('from') or {}).get('id')}
        tx_id = successful.get('telegram_payment_charge_id')
        if not tx_id:
            payment.error_code = 'missing_transaction_id'
            payment.save(update_fields=['provider_data', 'error_code', 'updated_at'])
            return
        if Payment.objects.filter(external_transaction_id=tx_id).exclude(pk=payment.pk).exists():
            payment.error_code = 'duplicate_external_transaction'
            payment.save(update_fields=['provider_data', 'error_code', 'updated_at'])
            return
        payment.external_transaction_id = tx_id
        if payment.status != Payment.Status.PENDING or not payment.expires_at or payment.expires_at <= timezone.now() or payment.registration.status != Registration.Status.AWAITING_PAYMENT:
            payment.error_code = 'late_or_cancelled_successful_payment'
            payment.save(update_fields=['external_transaction_id', 'provider_data', 'error_code', 'updated_at'])
            return
        payment.error_code = 'awaiting_bale_inquiry'
        payment.save(update_fields=['external_transaction_id', 'provider_data', 'error_code', 'updated_at'])
        try:
            inquiry = api_call('inquireTransaction', {'transaction_id': successful.get('telegram_payment_charge_id')})
            finalize_verified_payment(payment, inquiry, successful, message)
        except Exception as exc:
            payment.error_code = 'inquiry_failed_or_mismatch'
            payment.provider_data = {**payment.provider_data, 'inquiry_error': type(exc).__name__}
            payment.save(update_fields=['external_transaction_id', 'error_code', 'provider_data', 'updated_at'])


@transaction.atomic
def inquire_payment(payment_id):
    payment = Payment.objects.select_for_update().select_related('registration').get(pk=payment_id)
    if payment.method != Payment.Method.BALE or not payment.external_transaction_id:
        raise ValidationError('شناسه تراکنش بله برای استعلام موجود نیست.')
    result = api_call('inquireTransaction', {'transaction_id': payment.external_transaction_id})
    successful = payment.provider_data.get('successful_payment', {})
    finalize_verified_payment(payment, result, successful, {'from': {}})
    return payment
