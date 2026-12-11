"""Server-side Bale wallet integration; no webhook is trusted as payment proof."""
import json
import re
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
    return (f'{prefix}مسجدالمهدی (عج)\n'
            f'پرداخت شما با موفقیت تأیید شد.\n'
            f'ثبت‌نام‌کننده: {registration.full_name or "ثبت‌نام‌کننده"}\n'
            f'برنامه: {registration.program.title}\n'
            f'مبلغ پرداخت‌شده: {payment.amount} تومان\n'
            f'کد پیگیری: {registration.tracking_code}\n'
            f'ثبت‌نام شما نهایی شد.')


ORG_NAME = '\\u0645\\u0633\\u062c\\062f\\u0627\\u0644\\u0645\\u0647\\062f\\06cc (\\u0639\\u062c)'
TEST_PREFIX = '\\u0622\\u0632\\u0645\\0627\\06cc\\0634\\06cc | '


def fa_digits(value):
    return str(value).translate(str.maketrans('0123456789', '\u06f0\u06f1\u06f2\u06f3\u06f4\u06f5\u06f6\u06f7\u06f8\u06f9'))


def format_toman(value):
    return fa_digits(f'{int(Decimal(value)):,}'.replace(',', '\u066c'))


def escape_html(value):
    from html import escape
    return escape(str(value), quote=False)


def is_test_mode():
    config = PaymentConfiguration.objects.filter(pk=1).first()
    return bool(config and config.bale_test_mode)


def bale_message(kind, **values):
    test = TEST_PREFIX if is_test_mode() and kind in {'invoice_sent', 'waiting', 'financial_review', 'success'} else ''
    messages = {
        'welcome': f'👋 <b>{ORG_NAME} | پرداخت امن</b>\\n\\nبرای شروع پرداخت، از لینک پرداخت سایت استفاده کنید.\\n\\n🕌 {ORG_NAME}',
        'invalid': f'⚠️ <b>درخواست پرداخت معتبر نیست</b>\\n\\nاین درخواست منقضی یا نامعتبر است. لطفاً از سایت درخواست جدیدی ایجاد کنید.\\n\\n🕌 {ORG_NAME}',
        'already_paid': f'✅ <b>ثبت‌نام قبلاً نهایی شده است</b>\\n\\nاین ثبت‌نام پرداخت شده و نیازی به پرداخت دوباره ندارد.\\n\\n🕌 {ORG_NAME}',
        'not_payable': f'ℹ️ <b>امکان پرداخت وجود ندارد</b>\\n\\nوضعیت این ثبت‌نام اجازه پرداخت جدید نمی‌دهد.\\n\\n🕌 {ORG_NAME}',
        'invoice_sent': f'🧾 <b>صورتحساب ثبت‌نام</b>\\n\\nلطفاً برای تکمیل ثبت‌نام، هزینه برنامه را پرداخت کنید. پس از تأیید پرداخت، ثبت‌نام شما به‌صورت خودکار نهایی می‌شود.\\n\\n🕌 {ORG_NAME}',
        'waiting': f'⏳ <b>پرداخت شما در حال بررسی است</b>\\n\\nاطلاعات پرداخت دریافت شده است. لطفاً تا مشخص شدن نتیجه، دوباره پرداخت نکنید.\\n\\n🕌 {ORG_NAME}',
        'financial_review': f'🔎 <b>پرداخت نیازمند بررسی مالی است</b>\\n\\nاطلاعات تراکنش حفظ شده و مسئول مالی آن را بررسی می‌کند.\\n\\n🕌 {ORG_NAME}',
        'success': (f'✅ <b>پرداخت موفق | ثبت‌نام قطعی شد</b>\\n\\n'
                    f'{escape_html(values.get("full_name") or "ثبت‌نام‌کننده")} عزیز، ثبت‌نام شما با موفقیت نهایی شد. 🌹\\n\\n'
                    f'━━━━━━━━━━━━━━\\n\\n📌 <b>برنامه:</b> {escape_html(values["program"])}\\n\\n'
                    f'💰 <b>مبلغ پرداختی:</b> {format_toman(values["amount"])} تومان\\n\\n'
                    f'🔖 <b>کد پیگیری:</b> {fa_digits(values["code"])}\\n\\n'
                    f'━━━━━━━━━━━━━━\\n\\nدیگر نیازی به ارسال رسید پرداخت نیست.\\n\\nمشتاق دیدار شما هستیم. 💚\\n\\n🕌 {ORG_NAME}')
    }
    text = test + messages[kind]
    text = text.replace('\\n', '\n')
    return re.sub(r'\\(u[0-9a-fA-F]{4}|U[0-9a-fA-F]{8})',
                  lambda match: chr(int(match.group(1)[1:], 16)), text)


ORG_NAME = '\u0645\u0633\u062c\u062f\u0627\u0644\u0645\u0647\u062f\u06cc (\u0639\u062c)'
TEST_PREFIX = '\u0622\u0632\u0645\u0627\u06cc\u0634\u06cc | '


def bale_message(kind, **values):
    test = TEST_PREFIX if is_test_mode() and kind in {'invoice_sent', 'waiting', 'financial_review', 'success'} else ''
    full_name = values.get('full_name') or '\u062b\u062b\u062a\u200c\u0646\u0627\u0645\u200c\u06a9\u0646\u0646\u062f\u0647'
    program = values.get('program') or ''
    amount = values.get('amount') or 0
    code = values.get('code') or ''
    values.setdefault('program', program)
    values.setdefault('amount', amount)
    values.setdefault('code', code)
    messages = {
        'welcome': f'\U0001f44b <b>{ORG_NAME} | \u067e\u0631\u062f\u0627\u062e\u062a \u0627\u0645\u0646</b>\\n\\n\u0628\u0631\u0627\u06cc \u0634\u0631\u0648\u0639 \u067e\u0631\u062f\u0627\u062e\u062a\u060c \u0627\u0632 \u0644\u06cc\u0646\u06a9 \u067e\u0631\u062f\u0627\u062e\u062a \u0633\u0627\06cc\u062a \u0627\u0633\u062a\u0641\u0627\u062f\u0647 \u06a9\u0646\u06cc\u062f.\\n\\n\U0001f54c {ORG_NAME}',
        'invalid': f'\u26a0\ufe0f <b>\u062f\u0631\u062e\u0648\u0627\u0633\u062a \u067e\u0631\u062f\u0627\u062e\u062a \u0645\u0639\u062a\u0628\u0631 \u0646\u06cc\u0633\u062a</b>\\n\\n\u0627\u06cc\u0646 \u062f\u0631\u062e\u0648\u0627\u0633\u062a \u0645\u0646\u0642\u0636\u06cc \u06cc\u0627 \u0646\u0627\u0645\u0639\u062a\u0628\u0631 \u0627\u0633\u062a.\\n\\n\U0001f54c {ORG_NAME}',
        'already_paid': f'\u2705 <b>\u062b\u0628\u062a\u200c\u0646\u0627\u0645 \u0642\u0628\u0644\u0627\u064b \u0646\u0647\u0627\u06cc\u06cc \u0634\u062f\u0647 \u0627\u0633\u062a</b>\\n\\n\u0646\u06cc\u0627\u0632\u06cc \u0628\u0647 \u067e\u0631\u062f\u0627\u062e\u062a \u062f\u0648\u0628\u0627\u0631\u0647 \u0646\u062f\u0627\u0631\u062f.\\n\\n\U0001f54c {ORG_NAME}',
        'not_payable': f'\u2139\ufe0f <b>\u0627\u0645\u06a9\u0627\u0646 \u067e\u0631\u062f\u0627\u062e\u062a \u0648\u062c\u0648\u062f \u0646\u062f\u0627\u0631\u062f</b>\\n\\n\u0648\u0636\u0639\u06cc\u062a \u062b\u0628\u062a\u200c\u0646\u0627\u0645 \u0627\u062c\u0627\u0632\u0647 \u067e\u0631\u062f\u0627\u062e\u062a \u062c\u062f\u06cc\u062f \u0646\u0645\u06cc\u200c\u062f\u0647\u062f.\\n\\n\U0001f54c {ORG_NAME}',
        'invoice_sent': f'\U0001f9fe <b>\u0635\u0648\u0631\u062a\u062d\u0633\u0627\u0628 \u0627\u0631\u0633\u0627\u0644 \u0634\u062f</b>\\n\\n\u0644\u0637\u0641\u0627\u064b \u067e\u0631\u062f\u0627\u062e\u062a \u0631\u0627 \u062a\u06a9\u0645\u06cc\u0644 \u06a9\u0646\u06cc\u062f.\\n\\n\U0001f54c {ORG_NAME}',
        'waiting': f'\u23f3 <b>\u067e\u0631\u062f\u0627\u062e\u062a \u062f\u0631 \u062d\u0627\u0644 \u0627\u0633\u062a\u0639\u0644\u0627\u0645</b>\\n\\n\u0646\u062a\u06cc\u062c\u0647 \u062a\u0631\u0627\u06a9\u0646\u0634 \u0628\u0631\u0631\u0633\u06cc \u0645\u06cc\u200c\u0634\u0648\u062f.\\n\\n\U0001f54c {ORG_NAME}',
        'financial_review': f'\U0001f50e <b>\u067e\u0631\u062f\u0627\u062e\u062a \u0646\u06cc\u0627\u0632\u0645\u0646\u062f \u0628\u0631\u0631\u0633\u06cc \u0645\u0627\u0644\u06cc</b>\\n\\n\u0627\u0637\u0644\u0627\u0639\u0627\u062a \u062a\u0631\u0627\u06a9\u0646\u0634 \u062d\u0641\u0638 \u0634\u062f\u0647 \u0627\u0633\u062a.\\n\\n\U0001f54c {ORG_NAME}',
        'success': (f'\u2705 <b>\u067e\u0631\u062f\u0627\u062e\u062a \u0645\u0648\u0641\u0642 | \u062b\u0628\u062a\u200c\u0646\u0627\u0645 \u0642\u0637\u0639\u06cc \u0634\u062f</b>\\n\\n'
                    f'{escape_html(full_name)} \u0639\u0632\u06cc\u0632\u060c \u062b\u062b\u062a\u200c\u0646\u0627\u0645 \u0634\u0645\u0627 \u0646\u0647\u0627\u06cc\u06cc \u0634\u062f. \U0001f339\\n\\n━━━━━━━━━━━━━━\\n\\n'
                    f'\U0001f4cc <b>\u0628\u0631\u0646\u0627\u0645\u0647:</b> {escape_html(values["program"])}\\n\\n\U0001f4b0 <b>\u0645\u0628\u0644\u063a:</b> {format_toman(values["amount"])} \u062a\u0648\u0645\u0627\u0646\\n\\n\U0001f516 <b>\u06a9\u062f \u067e\u06cc\u06af\u06cc\u0631\u06cc:</b> {fa_digits(values["code"])}\\n\\n━━━━━━━━━━━━━━\\n\\n\u062f\u06cc\u06af\u0631 \u0646\u06cc\u0627\u0632\u06cc \u0628\u0647 \u0627\u0631\u0633\u0627\u0644 \u0631\u0633\u06cc\u062f \u0646\u06cc\u0633\u062a.\\n\\n\U0001f54c {ORG_NAME}')
    }
    text = test + messages[kind]
    text = text.replace('\\n', '\n')
    return re.sub(r'\\(u[0-9a-fA-F]{4}|U[0-9a-fA-F]{8})',
                  lambda match: chr(int(match.group(1)[1:], 16)), text)


def bale_message(kind, **values):
    test = TEST_PREFIX if is_test_mode() and kind in {'invoice_sent', 'waiting', 'financial_review', 'success'} else ''
    full_name = values.get('full_name') or 'ثبت‌نام‌کننده'
    program = values.get('program') or ''
    amount = values.get('amount') or 0
    code = values.get('code') or ''
    messages = {
        'welcome': f'👋 به {ORG_NAME} خوش آمدید\\n\\nاز طریق این بازو می‌توانید هزینه ثبت‌نام خود در برنامه‌های مسجدالمهدی را پرداخت کنید.\\n\\nبرای شروع، به سایت مراجعه کرده و گزینه «پرداخت در بله» را انتخاب کنید.\\n\\n🕌 {ORG_NAME}',
        'invalid': f'⚠️ لینک پرداخت معتبر نیست\\n\\nلطفاً به صفحه پیگیری ثبت‌نام در سایت مراجعه کرده و دوباره گزینه «پرداخت در بله» را انتخاب کنید.\\n\\n🕌 {ORG_NAME}',
        'already_paid': f'✅ ثبت‌نام شما نهایی شده است\\n\\nهزینه این ثبت‌نام قبلاً پرداخت و تأیید شده است. نیازی به پرداخت دوباره نیست.\\n\\n🕌 {ORG_NAME}',
        'not_payable': f'ℹ️ پرداخت در حال حاضر امکان‌پذیر نیست\\n\\nلطفاً برای مشاهده وضعیت ثبت‌نام و اقدام بعدی به سایت مراجعه کنید.\\n\\n🕌 {ORG_NAME}',
        'invoice_sent': f'🧾 صورتحساب ثبت‌نام\\n\\nلطفاً برای تکمیل ثبت‌نام، هزینه برنامه را پرداخت کنید.\\n\\n📌 برنامه: {program}\\n💳 مبلغ قابل پرداخت: {format_toman(amount)} تومان\\n\\nپس از تأیید پرداخت، ثبت‌نام شما به‌صورت خودکار نهایی می‌شود.\\nنیازی به ارسال رسید نیست.\\n\\n🕌 {ORG_NAME}',
        'waiting': f'⏳ پرداخت شما در حال بررسی است\\n\\nاطلاعات پرداخت دریافت شده است. لطفاً تا مشخص شدن نتیجه، دوباره پرداخت نکنید.\\n\\n🕌 {ORG_NAME}',
        'financial_review': f'🔎 پرداخت شما نیازمند بررسی است\\n\\nاطلاعات پرداخت شما ثبت شده است، اما تأیید نهایی به بررسی بیشتری نیاز دارد. پس از بررسی، نتیجه اعلام خواهد شد.\\n\\n🕌 {ORG_NAME}',
        'success': (f'✅ پرداخت موفق | ثبت‌نام نهایی شد\\n\\n{full_name} عزیز، ثبت‌نام شما با موفقیت نهایی شد. 🌹\\n\\n'
                    f'━━━━━━━━━━━━━━\\n\\n📌 برنامه: {program}\\n\\n💰 مبلغ پرداختی: {format_toman(amount)} تومان\\n\\n'
                    f'🔖 کد پیگیری: {fa_digits(code)}\\n\\n━━━━━━━━━━━━━━\\n\\nدیگر نیازی به ارسال رسید یا انجام اقدام دیگری نیست.\\n\\nمشتاق دیدار شما هستیم. 💚\\n\\n🕌 {ORG_NAME}')
    }
    return (test + messages[kind]).replace('\\n', '\n')


def bale_sms_text(payment):
    registration = payment.registration
    prefix = TEST_PREFIX if is_test_mode() else ''
    return (f'{prefix}{registration.full_name or "ثبت‌نام‌کننده"} عزیز، پرداخت شما برای '
            f'«{registration.program.title}» تأیید شد و ثبت‌نام شما نهایی گردید.\\n'
            f'کد پیگیری: {registration.tracking_code}\\n{ORG_NAME}').replace('\\n', '\n')


def bale_confirmation_text(payment):
    return bale_message('success', full_name=payment.registration.full_name,
                        program=payment.registration.program.title,
                        amount=payment.amount, code=payment.registration.tracking_code)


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
        send_message(chat_id, bale_message('welcome'))
        return
    payment = Payment.objects.select_related('registration__program').filter(
        bale_payload=payload, method=Payment.Method.BALE).first()
    config = configured()
    if not payment or not config or payment.status != Payment.Status.PENDING or not payment.expires_at or payment.expires_at <= timezone.now():
        send_message(chat_id, bale_message('invalid'))
        return
    try:
        ensure_payable(payment.registration, ignore_payment_id=payment.pk)
    except ValidationError:
        send_message(chat_id, bale_message('not_payable'))
        return
    if payment.bale_invoice_id:
        send_message(chat_id, bale_message('invoice_sent', program=payment.registration.program.title, amount=payment.amount))
        return
    invoice_title = '🧾 صورتحساب ثبت‌نام'
    test_prefix = '🧪 پرداخت آزمایشی\n\n' if is_test_mode() else ''
    description_tail = (f'\n\n💳 مبلغ قابل پرداخت: {format_toman(payment.amount)} تومان\n\n'
        'پس از تأیید پرداخت، ثبت‌نام شما به‌صورت خودکار نهایی می‌شود.\n\n'
        'نیازی به ارسال رسید نیست.\n\n'
        f'🕌 {ORG_NAME}')
    program_prefix = '📌 برنامه: '
    program_limit = max(0, 255 - len(test_prefix) - len(program_prefix) - len(description_tail))
    program_title = payment.registration.program.title[:program_limit]
    invoice_description = test_prefix + program_prefix + program_title + description_tail
    result = api_call('sendInvoice', {'chat_id': chat_id, 'title': invoice_title,
        'description': invoice_description, 'payload': payment.bale_payload,
        'provider_token': wallet_token(config), 'currency': 'IRR',
        'prices': [{'label': 'هزینه ثبت‌نام', 'amount': rial_amount(payment.amount)}]})
    invoice_id = (result or {}).get('message_id') if isinstance(result, dict) else None
    if invoice_id is not None:
        payment.bale_invoice_id = str(invoice_id)
        payment.save(update_fields=['bale_invoice_id', 'updated_at'])
    send_message(chat_id, bale_message('invoice_sent', program=payment.registration.program.title, amount=payment.amount))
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
            if settings.BALE_TEST_SMS_ENABLED and settings.DEBUG and getattr(settings, 'DJANGO_ENV', 'development') == 'development':
                queue_notification(registration, f'bale-approved-sms:{payment.pk}', 'approved', text_override=bale_sms_text(payment))
                payment.sms_notification_status = 'queued_test_mode'
            else:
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
