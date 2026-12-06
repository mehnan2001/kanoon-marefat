"""Atomic edits of a program's active form; archived keys stay reserved."""
from django.db import transaction
from rest_framework.exceptions import ValidationError

from .models import Program, FormField
from .form_schema import validate_layout


@transaction.atomic
def save_form_fields(*, program_id, fields, deleted_ids, convert_legacy=False):
    # Registration snapshots lock the same program. A submission therefore
    # sees either the old definition or the fully saved new definition.
    from .capacity import lock_program
    program = lock_program(program_id)
    existing = {field.pk: field for field in FormField.all_objects.filter(program=program)}
    had_mobile=any(field.is_active and field.system_role=='registrant_mobile' for field in existing.values())
    reserved_keys = {field.key for field in existing.values()}
    # Older versions physically deleted fields. Their snapshots still reserve
    # those keys, even when no FormField row survives from that version.
    if any('id' not in field for field in fields):
        for snapshot in program.registrations.values_list('form_snapshot', flat=True).iterator():
            if isinstance(snapshot, list):
                reserved_keys.update(item['key'] for item in snapshot
                                     if isinstance(item, dict) and isinstance(item.get('key'), str))
    keys = [field['key'] for field in fields]
    ids = [field['id'] for field in fields if 'id' in field]
    if len(keys) != len(set(keys)):
        raise ValidationError({'key': 'کلید فیلدها نباید تکراری باشد.'})
    if len(ids) != len(set(ids)):
        raise ValidationError({'id': 'شناسه فیلدها نباید تکراری باشد.'})
    if len(deleted_ids) != len(set(deleted_ids)):
        raise ValidationError({'deleted_ids': 'شناسه حذف تکراری ارسال شده است.'})
    removed = set(deleted_ids)
    if removed & set(ids):
        raise ValidationError({'deleted_ids': 'یک فیلد هم‌زمان قابل ویرایش و حذف نیست.'})
    if removed - existing.keys():
        raise ValidationError({'deleted_ids': 'فیلد حذف‌شده متعلق به این برنامه نیست.'})
    active_ids = {pk for pk, field in existing.items() if field.is_active}
    if active_ids - set(ids) - removed:
        raise ValidationError({'fields': 'حذف ضمنی مجاز نیست؛ شناسه فیلدهای حذف‌شده را صریح ارسال کنید.'})
    for data in fields:
        pk = data.get('id')
        if pk is None:
            if data['key'] in reserved_keys:
                raise ValidationError({'key': 'این کلید قبلاً استفاده شده است؛ برای سؤال جدید کلید جدید بسازید.'})
        else:
            field = existing.get(pk)
            if field is None or not field.is_active:
                raise ValidationError({'id': 'فیلد فعال با این شناسه در این برنامه وجود ندارد.'})
            if data['key'] != field.key:
                raise ValidationError({'key': 'کلید فیلد موجود قابل تغییر نیست.'})
    # Validate the whole request before performing any mutation.
    try:
        validate_layout(fields)
    except ValueError as exc:
        raise ValidationError({'fields':str(exc)})
    for data in fields:
        values = {key: value for key, value in data.items() if key != 'id'}
        if 'id' in data:
            field = existing[data['id']]
            for key, value in values.items():
                setattr(field, key, value)
            field.save(update_fields=list(values))
        else:
            FormField.objects.create(program=program, **values)
    if removed:
        FormField.all_objects.filter(program=program, pk__in=removed, is_active=True).update(is_active=False)
    from registrations.identity import validate_identity_configuration
    validate_identity_configuration(program)
    from .eligibility import validate_age_configuration
    validate_age_configuration(program)
    from registrations.mobile import validate_mobile_configuration
    validate_mobile_configuration(program,require_mobile=had_mobile)
    if convert_legacy and program.legacy_identity_fields:
        program.legacy_identity_fields=False
        program.save(update_fields=['legacy_identity_fields'])
    return list(program.fields.all())
