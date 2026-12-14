from django.db import transaction
from django.utils import timezone
from django.conf import settings
from django.db.models import Q
from datetime import timedelta

from .models import Registration
from payments.models import Payment
from .review import locked_registration, event


def expiration_reason(registration, *, now=None):
    """Return the reason a registration is or is not expirable, without writes."""
    now = now or timezone.now()
    if registration.status == Registration.Status.CANCELLED:
        return 'cancelled'
    if registration.review_state not in {'', 'awaiting_receipt'}:
        return 'review_state_not_expirable'
    if not registration.payment_deadline:
        return 'missing_deadline'
    if registration.payment_deadline > now:
        return 'deadline_not_reached'
    if registration.payments.filter(status=Payment.Status.APPROVED).exists():
        return 'approved_payment_present'
    if registration.payments.filter(status=Payment.Status.PENDING).filter(
        Q(method=Payment.Method.CARD, receipt__gt='') |
        Q(method=Payment.Method.ONLINE) |
        Q(method=Payment.Method.BALE, external_transaction_id__gt='') |
        Q(method=Payment.Method.BALE, error_code__in=['awaiting_bale_inquiry', 'inquiry_failed_or_mismatch'])
    ).exists():
        return 'financial_evidence_pending'
    return 'eligible'


def reminder_reason(registration, *, now=None):
    """Return whether the exact reminder path would enqueue a reminder."""
    now = now or timezone.now()
    if (registration.status != Registration.Status.AWAITING_PAYMENT or registration.amount <= 0 or
            registration.review_state not in {'', 'awaiting_receipt'} or not registration.payment_deadline or
            registration.payment_deadline <= now or
            registration.payments.filter(status=Payment.Status.APPROVED).exists()):
        return 'not_remindable'
    if registration.payments.filter(status=Payment.Status.PENDING).filter(
        Q(method=Payment.Method.CARD, receipt__gt='') |
        Q(method=Payment.Method.ONLINE) |
        Q(method=Payment.Method.BALE, external_transaction_id__gt='') |
        Q(method=Payment.Method.BALE, error_code__in=['awaiting_bale_inquiry', 'inquiry_failed_or_mismatch'])
    ).exists():
        return 'financial_evidence_pending'
    key=f'payment-reminder:{registration.payment_deadline.isoformat()}'
    if registration.notifications.filter(event_key=key).exists():
        return 'already_queued'
    return 'eligible'


@transaction.atomic
def expire_registration(registration_id, *, now=None):
    now = now or timezone.now()
    program, registration = locked_registration(registration_id)
    if expiration_reason(registration, now=now) != 'eligible':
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
    if reminder_reason(registration, now=now) != 'eligible':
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
