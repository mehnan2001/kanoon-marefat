from pathlib import Path

from django.conf import settings
from django.db import transaction, IntegrityError
from django.db.models import Q
from django.utils import timezone
from datetime import timedelta
from django.views.decorators.debug import sensitive_variables
from rest_framework.exceptions import NotAuthenticated, ValidationError

from programs.models import Program
from programs.capacity import lock_program, resolve_group
from .models import Registration, Attachment
from .validation import validate_answers
from programs.form_schema import form_snapshot, form_revision as revision_of


@transaction.atomic
@sensitive_variables()
def register(*, user, program_id, full_name='', phone='', email='', answers=None, uploads=None, form_revision=None, registration_group='', submission_key=None, admin_mode=False):
    program = lock_program(program_id)
    from .submissions import submission_identity
    key,fingerprint=submission_identity(submission_key,user=user,program_id=program_id,answers=answers,uploads=uploads,
        full_name=full_name,phone=phone,email=email,form_revision=form_revision,registration_group=registration_group)
    if key:
        existing=Registration.objects.filter(submission_key=key).first()
        if existing:
            if existing.submission_fingerprint!=fingerprint:
                raise ValidationError({'submission_key':'این درخواست قبلاً ثبت شده است؛ برای ثبت‌نام فرد دیگر، فرم تازه‌ای باز کنید.'})
            existing._submission_replay=True
            return existing
    if not program.registration_enabled and not admin_mode:
        raise ValidationError({'program':'این برنامه اطلاع‌رسانی است و ثبت‌نام ندارد.'})
    now = timezone.now()
    if not admin_mode and program.kind in [Program.Kind.CAMP, Program.Kind.EVENT] and program.starts_at and program.starts_at <= now:
        raise ValidationError({'program': 'زمان برگزاری این برنامه گذشته و ثبت‌نام آن پایان یافته است.'})
    if not admin_mode and (program.status != Program.Status.PUBLISHED or not program.registration_open):
        raise ValidationError({'program': 'ثبت‌نام این برنامه بسته است.'})
    if program.login_required and not user.is_authenticated:
        raise NotAuthenticated('برای ثبت‌نام در این برنامه وارد حساب شوید.')
    if not admin_mode and program.registration_starts_at and now < program.registration_starts_at:
        raise ValidationError({'program': 'ثبت‌نام هنوز شروع نشده است.'})
    if not admin_mode and program.registration_ends_at and now >= program.registration_ends_at:
        raise ValidationError({'program': 'مهلت ثبت‌نام تمام شده است.'})
    active = program.registrations.exclude(status=Registration.Status.CANCELLED).exclude(review_state__in=['expired_initial','expired_payment'])
    registration_group=resolve_group(program,registration_group)
    if program.capacity_mode=='shared' and program.capacity is not None and active.count() >= program.capacity:
        raise ValidationError({'program': 'ظرفیت تکمیل شده است.'})
    fields = list(program.fields.all())
    # The manager form may be submitted from a stale list response that did
    # not carry the read-only revision.  Resolve the current revision on the
    # server for this privileged path; an explicitly supplied stale revision
    # is still rejected below.
    if admin_mode and form_revision is None:
        form_revision = revision_of(fields, legacy_identity_fields=program.legacy_identity_fields)
    from .identity import validate_identity_configuration
    validate_identity_configuration(program,fields)
    if (form_revision is not None or any(field.kind=='acceptance' for field in fields)) and form_revision!=revision_of(fields,legacy_identity_fields=program.legacy_identity_fields):
        raise ValidationError({'form_revision':'ساختار فرم یا متن قوانین تغییر کرده است؛ پس از نگه‌داشتن اطلاعات خود، صفحه را تازه و قوانین جدید را بررسی کنید.'})
    uploads = uploads or {}
    cleaned = validate_answers(fields, {} if answers is None else answers, uploads, skip_acceptance=admin_mode)
    from programs.eligibility import validate_registration_age, AGE_FIELDS
    validate_registration_age(program,fields,cleaned,registration_group)
    if not program.legacy_identity_fields:
        # Compatibility columns are projections of explicitly defined answers,
        # never inferred from labels or silently read from the user's profile.
        identity={}
        for field in fields:
            if field.profile_source and cleaned.get(field.key) and field.profile_source not in identity:
                identity[field.profile_source]=cleaned[field.key]
        full_name=(identity.get('full_name') or ' '.join(identity.get(key,'') for key in ['first_name','last_name']).strip())[:200]
        phone=identity.get('phone_number','')
        email=identity.get('email','')
    from .mobile import normalize_mobile
    if phone:
        try: phone=normalize_mobile(phone)
        except ValueError: pass  # Legacy non-Iranian contacts remain unchanged.
    snapshot = form_snapshot(fields)
    mobile=next((field for field in fields if field.system_role=='registrant_mobile'),None)
    if mobile: phone=cleaned[mobile.key]
    from .identity import participant_key,check_duplicate,DUPLICATE
    identity_key=participant_key(fields,cleaned,program.prevent_duplicate_national_id)
    check_duplicate(program,identity_key,fields)
    try:
        with transaction.atomic():
            registration = Registration.objects.create(
                participant_key=identity_key,submission_key=key,submission_fingerprint=fingerprint,
                program=program, user=user if user.is_authenticated else None, registration_group=registration_group,
                full_name=full_name, phone=phone, email=email, answers=cleaned, form_snapshot=snapshot,
                amount=program.price, status=Registration.Status.AWAITING_PAYMENT if program.price else Registration.Status.CONFIRMED,
                review_state=('awaiting_initial_approval' if program.price and program.requires_initial_approval else ('' if program.price else 'approved')),
                initial_approval_deadline=None,
                payment_deadline=(now + timedelta(hours=settings.REGISTRATION_PAYMENT_DEADLINE_HOURS)
                                  if program.price and not program.requires_initial_approval else None),
                eligibility_snapshot={**{key:getattr(program,key) for key in AGE_FIELDS},'starts_at':program.starts_at.isoformat() if program.starts_at else None,
                                      'capacity_mode':program.capacity_mode,'registration_group':registration_group},
            )
    except IntegrityError:
        replay=Registration.objects.filter(submission_key=key).first() if key else None
        if replay and replay.submission_fingerprint==fingerprint:
            replay._submission_replay=True
            return replay
        if replay:
            raise ValidationError({'submission_key':'شناسه درخواست قبلاً استفاده شده است؛ فرم تازه‌ای باز کنید.'})
        check_duplicate(program,identity_key,fields)
        raise
    saved_files = []
    try:
        for field in fields:
            upload = uploads.get(f'file_{field.key}')
            if upload:
                attachment = Attachment.objects.create(
                    registration=registration, field_key=field.key, file=upload,
                    original_name=Path(upload.name).name[:255],
                )
                saved_files.append(attachment.file)
    except Exception:
        for file in saved_files:
            file.delete(save=False)
        raise
    from .notifications import queue_notification
    if registration.amount and registration.review_state=='awaiting_initial_approval':
        queue_notification(registration,'created','awaiting_initial_approval')
    else:
        queue_notification(registration,'created','paid_created' if registration.amount else 'free_confirmed')
    return registration


@transaction.atomic
def revive_expired(*, registration_id, actor, hours=24, reason=''):
    """Restore one expired row without changing its identity or history."""
    from .review import locked_registration, event
    from .notifications import queue_notification
    if hours <= 0 or hours > 720:
        raise ValidationError({'hours': 'مهلت باید بین ۱ ساعت و ۳۰ روز باشد.'})
    if not reason.strip():
        raise ValidationError({'reason': 'دلیل احیا الزامی است.'})
    program, registration = locked_registration(registration_id)
    if registration.review_state not in {'expired_initial', 'expired_payment'}:
        raise ValidationError('فقط ثبت‌نام منقضی‌شده قابل احیا است.')
    if registration.amount <= 0:
        raise ValidationError('ثبت‌نام رایگان نیازی به احیای مهلت پرداخت ندارد.')
    if program.capacity_mode == 'shared' and program.capacity is not None:
        active = program.registrations.exclude(status=Registration.Status.CANCELLED).exclude(
            review_state__in=['expired_initial', 'expired_payment']).exclude(pk=registration.pk)
        if active.count() >= program.capacity:
            raise ValidationError({'capacity': 'ظرفیت برنامه تکمیل شده است.'})
    group = resolve_group(program, registration.registration_group, exclude_registration=registration.pk)
    before = registration.review_state
    registration.status = Registration.Status.AWAITING_PAYMENT
    registration.review_state = 'awaiting_receipt'
    registration.payment_deadline = timezone.now() + timedelta(hours=hours)
    registration.expired_at = None
    event(registration, 'admin_revived', actor, reason=reason.strip(), before=before,
          after=registration.review_state, deadline_hours=hours)
    registration.save(update_fields=['status','review_state','payment_deadline','expired_at','review_history','updated_at'])
    queue_notification(registration, f'revived:{registration.payment_deadline.isoformat()}', 'payment_extended')
    return registration


@transaction.atomic
def record_manual_payment(*, registration_id, actor, amount, method, paid_at=None,
                          reference='', receipt=None, note=''):
    """Create an auditable manager-entered payment; never represents Bale/online verification."""
    from .review import locked_registration, event
    from .notifications import queue_notification, approval_key
    from payments.models import Payment
    from django.utils.dateparse import parse_datetime
    program, registration = locked_registration(registration_id)
    if registration.status == Registration.Status.CANCELLED:
        raise ValidationError('ثبت‌نام لغوشده قابل نهایی‌سازی نیست.')
    if amount <= 0 or amount != registration.amount:
        raise ValidationError({'amount': 'مبلغ پرداخت باید دقیقاً برابر مبلغ ثبت‌نام باشد.'})
    if registration.payments.filter(status=Payment.Status.APPROVED).exists():
        raise ValidationError('برای این ثبت‌نام پرداخت موفق قبلی وجود دارد.')
    if registration.payments.filter(status=Payment.Status.PENDING).filter(
        Q(method=Payment.Method.ONLINE) | Q(method=Payment.Method.BALE, external_transaction_id__gt='')
    ).exists():
        raise ValidationError('تراکنش درگاه یا بله در حال بررسی است؛ پرداخت تکراری ثبت نشد.')
    payment = Payment.objects.create(registration=registration, method=Payment.Method.CARD,
        amount=amount, paid_at=paid_at or timezone.now(), reference=reference,
        receipt=receipt, status=Payment.Status.APPROVED, review_note=note,
        reviewed_by=actor, reviewed_at=timezone.now(), gateway='manual_admin')
    before = registration.review_state
    registration.status = Registration.Status.CONFIRMED
    registration.review_state = 'approved'
    registration.payment_deadline = None
    event(registration, 'admin_manual_payment', actor, before=before, after='approved',
          payment_id=payment.pk, amount=str(amount), method='manual_card', reference=reference, note=note)
    registration.save(update_fields=['status','review_state','payment_deadline','review_history','updated_at'])
    queue_notification(registration, approval_key(registration), 'approved')
    return payment


@transaction.atomic
def cancel(registration_id,*,actor=None,reason=''):
    from .review import locked_registration,decide
    _,registration = locked_registration(registration_id)
    if registration.payments.filter(status='approved').exists():
        raise ValidationError('ثبت‌نام پرداخت‌شده نیازمند رسیدگی و بازپرداخت دستی است.')
    if not reason.strip(): raise ValidationError({'reason':'دلیل لغو ثبت‌نام الزامی است.'})
    return decide(registration_id=registration.pk,actor=actor,action='cancel',reason='other',public_message=reason)
