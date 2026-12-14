from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from registrations.models import Registration
from .gateways import get_gateway, GatewayUnavailable
from .models import Payment, PaymentConfiguration


def ensure_payable(registration,allow_correction=False,ignore_payment_id=None):
    if registration.program.requires_initial_approval and registration.review_state not in {'awaiting_receipt', 'needs_correction'}:
        raise ValidationError('ثبت‌نام شما هنوز در انتظار بررسی اولیه است. پس از تأیید، امکان پرداخت فراهم خواهد شد.')
    if registration.review_state=='needs_correction' and not allow_correction:
        raise ValidationError('از فرم اصلاح ثبت‌نام برای ارسال موارد مجاز استفاده کنید.')
    if registration.status != Registration.Status.AWAITING_PAYMENT or registration.amount <= 0:
        raise ValidationError('درخواست پرداخت در حال حاضر امکان‌پذیر نیست. لطفاً وضعیت ثبت‌نام را بررسی کنید.')
    if registration.payment_deadline and registration.payment_deadline <= timezone.now():
        raise ValidationError('مهلت پرداخت این ثبت‌نام به پایان رسیده است.')
    pending = registration.payments.filter(status=Payment.Status.PENDING).filter(
        Q(method=Payment.Method.CARD, receipt__gt='') |
        Q(method=Payment.Method.ONLINE) |
        Q(method=Payment.Method.BALE, external_transaction_id__gt='') |
        Q(method=Payment.Method.BALE, error_code__in=['awaiting_bale_inquiry', 'inquiry_failed_or_mismatch'])
    )
    if ignore_payment_id:
        pending = pending.exclude(pk=ignore_payment_id)
    if pending.exists():
        raise ValidationError('پرداخت شما در حال بررسی است. لطفاً تا مشخص شدن نتیجه، دوباره پرداخت نکنید.')


@transaction.atomic
def submit_receipt(*, registration_id, receipt, reference='', paid_at=None,for_correction=False):
    from registrations.review import locked_registration
    _, registration = locked_registration(registration_id)
    ensure_payable(registration,allow_correction=for_correction)
    # An invoice is not financial evidence.  A real Bale transaction is
    # deliberately left untouched so a late callback/inquiry remains safe.
    registration.payments.filter(method=Payment.Method.BALE, status=Payment.Status.PENDING,
                                 external_transaction_id='', error_code='').update(
        status=Payment.Status.REJECTED, error_code='replaced_by_card',
        review_note='صورتحساب بله پرداخت نشد و کاربر کارت‌به‌کارت را انتخاب کرد.',
        reviewed_at=timezone.now(), updated_at=timezone.now())
    configuration = PaymentConfiguration.objects.filter(pk=1, card_enabled=True).first()
    if not configuration or not configuration.card_number or not configuration.card_holder:
        raise ValidationError('کارت‌به‌کارت هنوز توسط مدیر تنظیم نشده است.')
    payment=Payment.objects.create(registration=registration, amount=registration.amount,
                                  receipt=receipt, reference=reference, paid_at=paid_at)
    if not for_correction:
        from registrations.review import event
        registration.review_state='awaiting_review'
        event(registration,'receipt_submitted',public_message='رسید پرداخت شما دریافت شد و در انتظار بررسی مسئول ثبت‌نام است.')
        registration.save(update_fields=['review_state','review_history','updated_at'])
    from registrations.notifications import queue_notification,approval_key
    if not for_correction:
        queue_notification(registration,f'receipt:{payment.pk}','receipt_received')
    return payment


@transaction.atomic
def review_payment(*, payment_id, reviewer, approve, note=''):
    registration_id = Payment.objects.values_list('registration_id', flat=True).get(pk=payment_id)
    registration = Registration.objects.select_for_update().get(pk=registration_id)
    payment = Payment.objects.select_for_update().get(pk=payment_id)
    if payment.method != Payment.Method.CARD:
        raise ValidationError('پرداخت آنلاین فقط از طریق استعلام درگاه تأیید می‌شود.')
    if not payment.receipt:
        raise ValidationError('برای بررسی رسید، ابتدا باید رسید واقعی کارت‌به‌کارت ارسال شده باشد.')
    if payment.status != Payment.Status.PENDING:
        raise ValidationError('این پرداخت قبلاً بررسی شده است.')
    if registration.status != Registration.Status.AWAITING_PAYMENT:
        raise ValidationError('وضعیت ثبت‌نام اجازهٔ بررسی پرداخت را نمی‌دهد.')
    if registration.review_state=='needs_correction':
        raise ValidationError('ابتدا اصلاحات ثبت‌نام باید دریافت شود.')
    if payment.amount != registration.amount:
        raise ValidationError('مبلغ پرداخت با ثبت‌نام مطابقت ندارد.')
    payment.status = Payment.Status.APPROVED if approve else Payment.Status.REJECTED
    payment.review_note, payment.reviewed_by, payment.reviewed_at = note, reviewer, timezone.now()
    payment.save(update_fields=['status', 'review_note', 'reviewed_by', 'reviewed_at', 'updated_at'])
    if approve:
        registration.status = Registration.Status.CONFIRMED
        registration.review_state='approved'
    else:
        registration.review_state='needs_correction'
        registration.correction_scopes=['receipt']
    from registrations.review import event
    registration.public_message=note or ('ثبت‌نام تأیید شد.' if approve else 'رسید نیازمند اصلاح است.')
    event(registration,'payment_approved' if approve else 'correct',reviewer,public_message=registration.public_message,scopes=[] if approve else ['receipt'])
    registration.save(update_fields=['status','review_state','correction_scopes','public_message','review_history','updated_at'])
    from registrations.notifications import queue_notification,approval_key
    queue_notification(registration,approval_key(registration) if approve else f'payment-correction:{payment.pk}','approved' if approve else 'correct_receipt')
    return payment


@transaction.atomic
def start_online(*, registration_id):
    backend = get_gateway()
    if not settings.PAYMENT_CALLBACK_URL:
        raise GatewayUnavailable('آدرس بازگشت درگاه تنظیم نشده است.')
    registration = Registration.objects.select_for_update().get(pk=registration_id)
    ensure_payable(registration)
    payment = Payment.objects.create(registration=registration, amount=registration.amount,
                                     method=Payment.Method.ONLINE, gateway=settings.PAYMENT_GATEWAY_BACKEND)
    session = backend.start(amount=payment.amount, callback_url=settings.PAYMENT_CALLBACK_URL, payment_id=payment.pk)
    if not session.authority or not session.redirect_url.startswith('https://'):
        raise GatewayUnavailable('پاسخ درگاه معتبر نیست.')
    payment.authority = session.authority
    payment.save(update_fields=['authority', 'updated_at'])
    return payment, session.redirect_url


@transaction.atomic
def verify_online(*, payment_id):
    registration_id = Payment.objects.values_list('registration_id', flat=True).get(pk=payment_id)
    registration = Registration.objects.select_for_update().get(pk=registration_id)
    payment = Payment.objects.select_for_update().get(pk=payment_id)
    if payment.method != Payment.Method.ONLINE:
        raise ValidationError('این پرداخت مربوط به درگاه نیست.')
    if payment.status == Payment.Status.APPROVED:
        return payment
    if payment.status != Payment.Status.PENDING or registration.status != Registration.Status.AWAITING_PAYMENT:
        raise ValidationError('این پرداخت قابل تأیید نیست.')
    verified = get_gateway(payment.gateway).verify(authority=payment.authority, amount=payment.amount)
    if verified.authority != payment.authority or verified.amount != payment.amount or not verified.reference:
        raise ValidationError('استعلام درگاه با پرداخت مطابقت ندارد.')
    payment.status, payment.reference, payment.reviewed_at = Payment.Status.APPROVED, verified.reference, timezone.now()
    payment.save(update_fields=['status', 'reference', 'reviewed_at', 'updated_at'])
    registration.status = Registration.Status.CONFIRMED
    registration.review_state='approved'
    from registrations.review import event
    event(registration,'online_approved',public_message='پرداخت آنلاین تأیید شد.')
    registration.save(update_fields=['status','review_state','review_history', 'updated_at'])
    from registrations.notifications import queue_notification,approval_key
    queue_notification(registration,approval_key(registration),'approved')
    return payment
