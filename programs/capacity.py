"""Capacity policy shared by registration and program configuration."""
from django.db import connection, OperationalError
from django.db.models import F, Count, Q
from rest_framework.exceptions import ValidationError, APIException

from .models import Program

GROUPS = {'women':'خانم‌ها', 'men':'آقایان'}


class CapacityBusy(APIException):
    status_code=503
    default_detail='سامانه ثبت‌نام مشغول است؛ چند لحظه دیگر دوباره تلاش کنید.'


def lock_program(pk):
    # SQLite ignores SELECT FOR UPDATE. Acquire its writer lock before any
    # reads in the transaction, avoiding a deferred read-to-write upgrade.
    if connection.vendor == 'sqlite':
        try:
            Program.objects.filter(pk=pk).update(capacity_mode=F('capacity_mode'))
        except OperationalError as exc:
            if 'locked' in str(exc).lower() or 'busy' in str(exc).lower():
                raise CapacityBusy() from exc
            raise
    return Program.objects.select_for_update().get(pk=pk)


def group_capacities(program):
    # Expired reservations have released their slot.  Keep the historical
    # registration row, but do not count it as an effective reservation.
    active=program.registrations.exclude(status='cancelled').exclude(
        review_state__in=['expired_initial', 'expired_payment'])
    counts=({key:getattr(program,key+'_count') for key in GROUPS}
            if all(hasattr(program,key+'_count') for key in GROUPS)
            else active.aggregate(**{key:Count('pk',filter=Q(registration_group=key)) for key in GROUPS}))
    return {key:{'label':label, 'enabled':getattr(program,key+'_enabled'),
                 'capacity':getattr(program,key+'_capacity'),
                 'count':counts[key],
                 'remaining':max(0,(getattr(program,key+'_capacity') or 0)-counts[key])}
            for key,label in GROUPS.items()}


def validate_capacity_settings(program):
    active=program.registrations.exclude(status='cancelled') if program.pk else None
    if program.capacity_mode=='shared':
        if active is not None and program.capacity is not None and active.count()>program.capacity:
            raise ValidationError({'capacity':'ظرفیت جدید کمتر از تعداد ثبت‌نام‌های مؤثر است.'})
        return
    if not program.women_enabled and not program.men_enabled:
        raise ValidationError({'capacity_mode':'حداقل یک گروه باید فعال باشد.'})
    if active is not None and active.filter(registration_group='').exists():
        raise ValidationError({'capacity_mode':'ثبت‌نام مؤثر بدون گروه وجود دارد؛ تغییر به ظرفیت تفکیکی مجاز نیست. گروه سوابق قبلی حدس زده نمی‌شود.'})
    for key in GROUPS:
        enabled=getattr(program,key+'_enabled'); capacity=getattr(program,key+'_capacity')
        count=active.filter(registration_group=key).count() if active is not None else 0
        if enabled and capacity is None:
            raise ValidationError({key+'_capacity':'ظرفیت گروه فعال را وارد کنید.'})
        if count and (not enabled or count>(capacity or 0)):
            raise ValidationError({key+'_capacity':'این تغییر با تعداد ثبت‌نام‌های مؤثر گروه سازگار نیست.'})


def resolve_group(program, requested,exclude_registration=None):
    if program.capacity_mode=='shared':
        return ''
    allowed=[key for key in GROUPS if getattr(program,key+'_enabled')]
    selected=requested or (allowed[0] if len(allowed)==1 else '')
    if selected not in allowed:
        raise ValidationError({'registration_group':'یک گروه مجاز ثبت‌نام را انتخاب کنید.'})
    limit=getattr(program,selected+'_capacity')
    active=program.registrations.exclude(status='cancelled').exclude(
        review_state__in=['expired_initial', 'expired_payment'])
    if exclude_registration: active=active.exclude(pk=exclude_registration)
    if limit is None or active.filter(registration_group=selected).count()>=limit:
        raise ValidationError({'registration_group':'ظرفیت گروه انتخاب‌شده تکمیل شده است.'})
    return selected
