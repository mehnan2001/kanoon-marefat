"""Central Bale wallet-payment integration.

The website never trusts a deep-link or webhook as proof of payment. The bot
webhook validates the payload and the official SuccessfulPayment fields, then
the server may re-check the transaction with inquireTransaction.
"""
import json
import secrets
from datetime import timedelta
from decimal import Decimal
from urllib.parse import quote
from urllib.request import Request, urlopen

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from registrations.models import Registration
from .models import Payment, PaymentConfiguration
from .services import ensure_payable


def rial_amount(toman):
    return int(Decimal(toman) * 10)


def configured():
    c = PaymentConfiguration.objects.filter(pk=1, bale_enabled=True).first()
    return c if c and c.bale_username and settings.BALE_BOT_TOKEN and settings.BALE_WALLET_TOKEN else None


@transaction.atomic
def create_request(registration_id):
    registration = Registration.objects.select_for_update().get(pk=registration_id)
    ensure_payable(registration)
    config = configured()
    if not config:
        raise ValidationError('پرداخت بله هنوز توسط مدیر تنظیم و فعال نشده است.')
    now = timezone.now()
    payment = Payment.objects.create(
        registration=registration, amount=registration.amount, method=Payment.Method.BALE,
        gateway='bale', bale_payload=secrets.token_urlsafe(32),
        expires_at=now + timedelta(minutes=settings.BALE_PAYMENT_EXPIRY_MINUTES),
    )
    template = settings.BALE_BOT_DEEPLINK_TEMPLATE
    return payment, template.format(username=config.bale_username, payload=quote(payment.bale_payload, safe=''))


def api_call(method, payload):
    token = settings.BALE_BOT_TOKEN
    body = json.dumps(payload).encode()
    request = Request(f'https://tapi.bale.ai/bot{token}/{method}', data=body,
                      headers={'Content-Type': 'application/json'}, method='POST')
    with urlopen(request, timeout=settings.BALE_API_TIMEOUT) as response:
        data = json.loads(response.read())
    if not data.get('ok'):
        raise RuntimeError(f'bale_{method.lower()}_{data.get("error_code", "error")}')
    return data.get('result')


def handle_update(update):
    """Handle /start, pre_checkout_query and successful_payment updates.

    This function is deliberately small and idempotent so it can be called by
    either a Django webhook or a test fixture.
    """
    if 'pre_checkout_query' in update:
        query = update['pre_checkout_query']
        payload = query.get('invoice_payload', '')
        payment = Payment.objects.filter(bale_payload=payload, method=Payment.Method.BALE).first()
        valid = bool(payment and payment.status == Payment.Status.PENDING and payment.expires_at and payment.expires_at > timezone.now() and rial_amount(payment.amount) == query.get('total_amount') and query.get('currency') == 'IRR')
        api_call('answerPreCheckoutQuery', {'pre_checkout_query_id': query['id'], 'ok': valid, **({} if valid else {'error_message': 'صورتحساب منقضی یا نامعتبر است.'})})
        return
    message = update.get('message') or {}
    successful = message.get('successful_payment')
    if not successful:
        return
    payment = Payment.objects.filter(bale_payload=successful.get('invoice_payload'), method=Payment.Method.BALE).first()
    if not payment:
        return
    with transaction.atomic():
        payment = Payment.objects.select_for_update().select_related('registration').get(pk=payment.pk)
        if payment.status == Payment.Status.APPROVED:
            return
        if payment.status != Payment.Status.PENDING or payment.expires_at <= timezone.now():
            payment.error_code = 'late_successful_payment'; payment.save(update_fields=['error_code', 'updated_at']); return
        if successful.get('currency') != 'IRR' or successful.get('total_amount') != rial_amount(payment.amount):
            payment.error_code = 'amount_or_currency_mismatch'; payment.save(update_fields=['error_code', 'updated_at']); return
        payment.status = Payment.Status.APPROVED
        payment.external_transaction_id = successful.get('telegram_payment_charge_id', '')
        payment.reference = successful.get('provider_payment_charge_id', '')
        payment.paid_at = timezone.now()
        payment.reviewed_at = payment.paid_at
        payment.provider_data = {'user_id': (message.get('from') or {}).get('id')}
        payment.save(update_fields=['status', 'external_transaction_id', 'reference', 'paid_at', 'reviewed_at', 'provider_data', 'updated_at'])
        registration = payment.registration
        registration.status = Registration.Status.CONFIRMED
        registration.review_state = 'approved'
        registration.public_message = 'پرداخت بله با موفقیت تأیید شد.'
        from registrations.review import event
        event(registration, 'bale_approved', public_message=registration.public_message)
        registration.save(update_fields=['status', 'review_state', 'public_message', 'updated_at'])


@transaction.atomic
def inquire_payment(payment_id):
    payment = Payment.objects.select_for_update().select_related('registration').get(pk=payment_id)
    if payment.method != Payment.Method.BALE or not payment.external_transaction_id:
        raise ValidationError('شناسه تراکنش بله برای استعلام موجود نیست.')
    result = api_call('inquireTransaction', {'transaction_id': payment.external_transaction_id})
    if result.get('id') != payment.external_transaction_id or result.get('amount') != rial_amount(payment.amount) or result.get('status') != 'paid':
        payment.provider_data = {'inquire': result}
        payment.error_code = 'inquire_not_paid_or_mismatch'
        payment.save(update_fields=['provider_data', 'error_code', 'updated_at'])
        return payment
    if payment.status != Payment.Status.APPROVED:
        payment.status = Payment.Status.APPROVED
        payment.paid_at = payment.paid_at or timezone.now()
        payment.save(update_fields=['status', 'paid_at', 'updated_at'])
        registration = payment.registration
        if registration.status == Registration.Status.AWAITING_PAYMENT:
            registration.status = Registration.Status.CONFIRMED
            registration.review_state = 'approved'
            registration.public_message = 'پرداخت بله با استعلام مدیر تأیید شد.'
            registration.save(update_fields=['status', 'review_state', 'public_message', 'updated_at'])
    return payment
