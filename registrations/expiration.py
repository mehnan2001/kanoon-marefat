from django.db import transaction
from django.utils import timezone

from .models import Registration
from .review import locked_registration, event


@transaction.atomic
def expire_registration(registration_id, *, now=None):
    now = now or timezone.now()
    program, registration = locked_registration(registration_id)
    if registration.status == Registration.Status.CANCELLED:
        return False
    if not program.requires_initial_approval:
        return False
    if registration.review_state == 'awaiting_initial_approval':
        if not registration.initial_approval_deadline or registration.initial_approval_deadline > now:
            return False
        state = 'expired_initial'
        action = 'initial_expired'
        message = 'مهلت تأیید اولیه مدیر به پایان رسید.'
    elif registration.review_state == 'awaiting_receipt':
        if not registration.payment_deadline or registration.payment_deadline > now:
            return False
        state = 'expired_payment'
        action = 'payment_expired'
        message = 'مهلت ارسال رسید پرداخت به پایان رسید.'
    else:
        return False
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
