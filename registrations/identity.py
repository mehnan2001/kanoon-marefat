"""Participant identity is independent of the applicant's account or phone."""
import re
from django.utils.crypto import salted_hmac
from rest_framework.exceptions import ValidationError

ROLE='national_id'
DUPLICATE='برای این شرکت‌کننده در این برنامه ثبت‌نام فعالی وجود دارد.'


def normalize_national_id(value):
    if not isinstance(value,str): raise ValueError('کد ملی ده‌رقمی معتبر وارد کنید.')
    value=value.strip().translate(str.maketrans('۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩','01234567890123456789'))
    if not re.fullmatch(r'[0-9]{10}',value) or len(set(value))==1:
        raise ValueError('کد ملی باید ده رقم و معتبر باشد.')
    remainder=sum(int(digit)*(10-index) for index,digit in enumerate(value[:9]))%11
    if int(value[-1])!=(remainder if remainder<2 else 11-remainder):
        raise ValueError('رقم کنترل کد ملی صحیح نیست؛ کد ملی را بررسی کنید.')
    return value


def validate_identity_configuration(program,fields=None):
    fields=list(program.fields.all()) if fields is None and program.pk else fields or []
    identities=[field for field in fields if field.system_role==ROLE]
    if len(identities)>1:
        raise ValidationError({'fields':'حداکثر یک فیلد فعال با کاربرد «کد ملی شرکت‌کننده» مجاز است.'})
    if program.prevent_duplicate_national_id and program.registration_enabled and program.registration_open and program.status=='published':
        if len(identities)!=1 or identities[0].kind!='text' or not identities[0].required:
            raise ValidationError({'prevent_duplicate_national_id':'برای فعال‌سازی ثبت‌نام با کنترل تکرار، دقیقاً یک فیلد متنی فعال و اجباری با کاربرد «کد ملی شرکت‌کننده» تعریف کنید.'})


def participant_key(fields,answers,enabled):
    field=next((field for field in fields if field.system_role==ROLE),None)
    if not enabled or field is None or not answers.get(field.key): return None
    return salted_hmac('registrations.participant.national-id',normalize_national_id(answers[field.key]),algorithm='sha256').hexdigest()


def check_duplicate(program,key,fields,exclude=None):
    if not key: return
    rows=program.registrations.exclude(status='cancelled').filter(participant_key=key)
    if exclude: rows=rows.exclude(pk=exclude)
    if rows.exists():
        field=next(field for field in fields if field.system_role==ROLE)
        raise ValidationError({'answers':{field.key:DUPLICATE}})


def sync_identity_policy(program):
    """Called under the program lock. Only derived columns change, never answers.

    Legacy snapshots without a designated identity are deliberately left unknown.
    """
    from .review import snapshot_fields
    rows=list(program.registrations.select_for_update())
    projected=[];seen=set()
    for row in rows:
        try: key=participant_key(snapshot_fields(row),row.answers,program.prevent_duplicate_national_id)
        except ValueError:
            raise ValidationError({'prevent_duplicate_national_id':'یکی از سوابق دارای کاربرد کد ملی، مقدار نامعتبر دارد؛ ابتدا با حفظ سابقه آن را بررسی کنید.'})
        if key and row.status!='cancelled':
            if key in seen:
                raise ValidationError({'prevent_duplicate_national_id':'سوابق فعال با کد ملی یکسان وجود دارد؛ فعال‌سازی کنترل تکرار تا بررسی این سوابق ممکن نیست.'})
            seen.add(key)
        projected.append((row,key))
    program.registrations.update(participant_key=None)
    for row,key in projected:
        if key: program.registrations.filter(pk=row.pk).update(participant_key=key)
