import re

from rest_framework.exceptions import ValidationError

MOBILE_ROLE='registrant_mobile'


def normalize_mobile(value):
    if not isinstance(value,str): raise ValueError('شماره موبایل ایران معتبر وارد کنید.')
    value=value.translate(str.maketrans('۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩','01234567890123456789'))
    value=re.sub(r'[\s-]','',value)
    if value.startswith('+98'): value='0'+value[3:]
    elif value.startswith('0098'): value='0'+value[4:]
    if not re.fullmatch(r'09[0-9]{9}',value): raise ValueError('شماره موبایل ایران باید مانند 09123456789 باشد.')
    return value


def mobile_available(value):
    try: normalize_mobile(value); return True
    except ValueError: return False


def validate_mobile_configuration(program,fields=None,require_mobile=False):
    fields=list(program.fields.all()) if fields is None and program.pk else fields or []
    mobiles=[field for field in fields if field.system_role==MOBILE_ROLE]
    if len(mobiles)>1:
        raise ValidationError({'fields':'حداکثر یک فیلد فعال با کاربرد «شماره موبایل ثبت‌نام‌کننده» مجاز است.'})
    if require_mobile and program.registration_enabled and program.registration_open and not mobiles:
        raise ValidationError({'registration_open':'برای فعال‌سازی ثبت‌نام، ابتدا یک فیلد شماره تماس با کاربرد سیستمی «شماره موبایل ثبت‌نام‌کننده» در فرم‌ساز تعریف کنید.'})
