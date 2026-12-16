from datetime import date
from decimal import Decimal, InvalidOperation
import re

from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import validate_email
from rest_framework.exceptions import ValidationError

from core.validators import validate_upload
from programs.models import FormField
from programs.form_schema import DISPLAY_KINDS, LIMITS


def validate_answers(fields, answers, uploads, *, skip_acceptance=False):
    if not isinstance(answers, dict):
        raise ValidationError({'answers': 'پاسخ‌ها باید یک شیء JSON باشند.'})
    allowed = {field.key for field in fields if field.kind not in DISPLAY_KINDS}
    file_keys = {f'file_{field.key}' for field in fields if field.kind == FormField.Kind.FILE}
    errors = {}
    unknown = set(answers) - allowed
    if unknown:
        errors['unknown_fields'] = sorted(unknown)
    if set(uploads) - file_keys:
        errors['unknown_files'] = sorted(set(uploads) - file_keys)
    cleaned = {}
    for field in fields:
        key, kind = field.key, field.kind
        if kind in DISPLAY_KINDS:
            continue
        rules = field.validation
        value = uploads.get(f'file_{key}') if kind == FormField.Kind.FILE else answers.get(key)
        if kind == FormField.Kind.FILE and key in answers:
            errors[key] = 'فایل را با multipart و نام file_' + key + ' ارسال کنید.'
            continue
        if value is None or value == '' or value == []:
            if field.required or field.system_role=='registrant_mobile':
                errors[key] = 'این فیلد اجباری است.'
            continue
        try:
            if kind in {FormField.Kind.TEXT, FormField.Kind.TEXTAREA, FormField.Kind.EMAIL, FormField.Kind.PHONE}:
                if field.system_role=='national_id':
                    from .identity import normalize_national_id
                    value=normalize_national_id(value)
                if field.system_role=='registrant_mobile':
                    from .mobile import normalize_mobile
                    value=normalize_mobile(value)
                limit = LIMITS['textarea_length'] if kind == FormField.Kind.TEXTAREA else LIMITS['text_length']
                limit = min(limit,LIMITS['profile_lengths'].get(field.profile_source,limit))
                if not isinstance(value, str) or not value.strip() or len(value.strip()) > min(rules.get('max_length',limit),limit):
                    raise ValueError('متن معتبر با طول مجاز وارد کنید.')
                value = value.strip()
                if len(value)<rules.get('min_length',0):
                    raise ValueError('متن کوتاه‌تر از حداقل طول مجاز است.')
                if kind == FormField.Kind.EMAIL:
                    validate_email(value)
                if kind == FormField.Kind.PHONE and not re.fullmatch(r'\+?[0-9]{10,15}', value):
                    raise ValueError('شماره تماس معتبر نیست.')
            elif kind == FormField.Kind.INTEGER:
                if type(value) is not int or abs(value) > 10**15:
                    raise ValueError('عدد صحیح معتبر وارد کنید.')
            elif kind == FormField.Kind.DECIMAL:
                if isinstance(value, bool) or not isinstance(value, (str, int, float)):
                    raise ValueError('عدد معتبر وارد کنید.')
                number = Decimal(str(value))
                if not number.is_finite() or abs(number) > 10**15 or number.as_tuple().exponent < -6:
                    raise ValueError('عدد باید متناهی و حداکثر دارای ۶ رقم اعشار باشد.')
                value = str(number)
            elif kind == FormField.Kind.BOOLEAN:
                if type(value) is not bool:
                    raise ValueError('فقط true یا false مجاز است.')
            elif kind == FormField.Kind.ACCEPTANCE:
                if type(value) is not bool or (field.required and value is not True and not skip_acceptance):
                    raise ValueError('برای ادامه باید قوانین را بپذیرید.')
            elif kind == FormField.Kind.DATE:
                if getattr(field,'system_role','')=='birth_date':
                    from programs.eligibility import parse_birth_date
                    value=parse_birth_date(value).isoformat()
                if not isinstance(value, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
                    raise ValueError('تاریخ را به شکل YYYY-MM-DD وارد کنید.')
                value = date.fromisoformat(value).isoformat()
                if ('min_date' in rules and value<rules['min_date']) or ('max_date' in rules and value>rules['max_date']):
                    raise ValueError('تاریخ خارج از محدوده مجاز است.')
            elif kind == FormField.Kind.SELECT:
                if not isinstance(value, str) or value not in field.choices:
                    raise ValueError('یکی از گزینه‌های مجاز را انتخاب کنید.')
            elif kind == FormField.Kind.MULTISELECT:
                if not isinstance(value, list) or any(not isinstance(item, str) or item not in field.choices for item in value):
                    raise ValueError('آرایه‌ای از گزینه‌های مجاز وارد کنید.')
                if len(set(value)) != len(value):
                    raise ValueError('گزینهٔ تکراری مجاز نیست.')
                if len(value)<rules.get('min_choices',0) or len(value)>rules.get('max_choices',len(field.choices)):
                    raise ValueError('تعداد گزینه‌های انتخاب‌شده در محدوده مجاز نیست.')
            elif kind == FormField.Kind.FILE:
                validate_upload(value)
                value = value.name
            if kind in {FormField.Kind.INTEGER,FormField.Kind.DECIMAL}:
                number=Decimal(str(value))
                if ('min' in rules and number<Decimal(str(rules['min']))) or ('max' in rules and number>Decimal(str(rules['max']))):
                    raise ValueError('عدد خارج از محدوده مجاز است.')
            cleaned[key] = value
        except (ValueError, TypeError, InvalidOperation, DjangoValidationError) as exc:
            errors[key] = exc.messages if isinstance(exc, DjangoValidationError) else str(exc)
    if errors:
        raise ValidationError({'answers': errors})
    return cleaned
