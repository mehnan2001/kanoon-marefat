from django.db import transaction
from django.utils import timezone
from django.conf import settings
from django.db.models import Q
from datetime import timedelta

from .models import Registration
from payments.models import Payment
from .review import locked_registration, event


@transaction.atomic
def expire_registration(registration_id, *, now=None):
    now = now or timezone.now()
    program, registration = locked_registration(registration_id)
    if registration.status == Registration.Status.CANCELLED:
        return False
    if registration.review_state not in {'', 'awaiting_receipt'}:
        return False
    if not registration.payment_deadline or registration.payment_deadline > now:
        return False
    # A submitted card receipt, or a Bale transaction already handed to the
    # provider, must be settled before expiry can cancel the registration.
    if registration.payments.filter(status=Payment.Status.PENDING).filter(
        Q(method=Payment.Method.CARD, receipt__gt='') |
        Q(method=Payment.Method.ONLINE) |
        Q(method=Payment.Method.BALE, external_transaction_id__gt='') |
        Q(method=Payment.Method.BALE, error_code__in=['awaiting_bale_inquiry', 'inquiry_failed_or_mismatch'])
    ).exists():
        return False
    state = 'expired_payment'
    action = 'payment_expired'
    message = 'مهلت ارسال رسید پرداخت به پایان رسید.'
    registration.status = Registration.Status.CANCELLED
    registration.review_state = state
    registration.expired_at = now
    registration.public_message = message
    registration.correction_scopes = []
    registration.payments.filter(status='pending').update(status='rejected', review_note=message, reviewed_at=now)
    event(registration, action, public_message=message)
    registration.save(update_fields=['status', 'review_state', 'expired_at', 'public_message',
                                     'correction_scopes', 'review_history', 'updated_at'])
    from .notifications import queue_notification
    queue_notification(registration, f'expired:{state}:{registration.expired_at.isoformat()}', action)
    return True


@transaction.atomic
def remind_payment(registration_id, *, now=None):
    now = now or timezone.now()
    program, registration = locked_registration(registration_id)
    if (registration.status != Registration.Status.AWAITING_PAYMENT or registration.amount <= 0 or
            registration.review_state not in {'', 'awaiting_receipt'} or not registration.payment_deadline or
            registration.payment_deadline <= now or
            registration.payments.filter(status=Payment.Status.APPROVED).exists()):
        return False
    if registration.payments.filter(status=Payment.Status.PENDING).filter(
        Q(method=Payment.Method.CARD, receipt__gt='') |
        Q(method=Payment.Method.ONLINE) |
        Q(method=Payment.Method.BALE, external_transaction_id__gt='') |
        Q(method=Payment.Method.BALE, error_code__in=['awaiting_bale_inquiry', 'inquiry_failed_or_mismatch'])
    ).exists():
        return False
    from .notifications import queue_notification
    key=f'payment-reminder:{registration.payment_deadline.isoformat()}'
    if registration.notifications.filter(event_key=key).exists():
        return False
    queue_notification(registration, key, 'payment_reminder')
    return True


def reminder_candidate(registration, *, now=None):
    now = now or timezone.now()
    deadline = registration.payment_deadline
    return bool(deadline and now < deadline <= now + timedelta(hours=settings.REGISTRATION_PAYMENT_REMINDER_HOURS))
