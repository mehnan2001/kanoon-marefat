"""Birth dates are answers, never inferred from an account or question label."""
from datetime import date
from zoneinfo import ZoneInfo
import re

import jdatetime
from django.utils import timezone
from rest_framework.exceptions import ValidationError


AGE_FIELDS=['min_age','max_age','women_min_age','women_max_age','men_min_age','men_max_age']


def age_limits(program,group=''):
    prefix=group+'_' if program.capacity_mode=='segmented' and group in ['women','men'] else ''
    return getattr(program,prefix+'min_age'),getattr(program,prefix+'max_age')


def has_age_limits(program):
    groups=[key for key in ['women','men'] if getattr(program,key+'_enabled')] if program.capacity_mode=='segmented' else ['']
    return any(any(value is not None for value in age_limits(program,group)) for group in groups)


def validate_age_configuration(program,fields=None):
    for prefix in ['','women_','men_']:
        low,high=getattr(program,prefix+'min_age'),getattr(program,prefix+'max_age')
        if any(value is not None and not 0<=value<=130 for value in [low,high]) or (low is not None and high is not None and low>high):
            raise ValidationError({prefix+'min_age':'محدوده سنی باید بین صفر تا ۱۳۰ سال و حداقل کمتر یا مساوی حداکثر باشد.'})
    if not program.registration_enabled or not has_age_limits(program): return
    if not (program.status=='published' or program.registration_open): return
    if not program.starts_at:
        raise ValidationError({'starts_at':'برای کنترل سن، تاریخ شروع برنامه را مشخص کنید.'})
    if fields is None:
        fields=list(program.fields.all()) if program.pk else []
    births=[field for field in fields if getattr(field,'system_role','')=='birth_date' and field.kind=='date']
    if len(births)!=1:
        raise ValidationError({'min_age':'برای انتشار یا فعال‌سازی این برنامه دقیقاً یک فیلد فعال تاریخ با کاربرد سیستمی «تاریخ تولد شرکت‌کننده» لازم است. ابتدا برنامه را پیش‌نویس ذخیره و فرم را تنظیم کنید.'})


def parse_birth_date(value):
    if not isinstance(value,str): raise ValueError('تاریخ تولد معتبر وارد کنید.')
    text=value.translate(str.maketrans('۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩','01234567890123456789')).strip()
    if not re.fullmatch(r'\d{4}[-/]\d{1,2}[-/]\d{1,2}',text):
        raise ValueError('تاریخ تولد را مانند ۱۳۹۰/۰۵/۱۲ یا 2011-08-03 وارد کنید.')
    year,month,day=map(int,re.split('[-/]',text))
    birthday=jdatetime.date(year,month,day).togregorian() if 1100<=year<=1699 else date(year,month,day)
    if birthday>timezone.localdate(timezone=ZoneInfo('Asia/Tehran')):
        raise ValueError('تاریخ تولد نمی‌تواند در آینده باشد.')
    return birthday


def check_birth_date(program,value,group=''):
    birthday=parse_birth_date(value)
    low,high=age_limits(program,group)
    if low is not None or high is not None:
        if not program.starts_at: raise ValueError('تاریخ شروع برنامه برای محاسبه سن مشخص نشده است.')
        reference=timezone.localtime(program.starts_at,ZoneInfo('Asia/Tehran')).date()
        age=reference.year-birthday.year-((reference.month,reference.day)<(birthday.month,birthday.day))
        if age<0 or (low is not None and age<low) or (high is not None and age>high):
            raise ValueError(f'سن در تاریخ شروع برنامه باید بین {low if low is not None else 0} و {high if high is not None else 130} سال باشد.')
    return birthday.isoformat()


def validate_registration_age(program,fields,answers,group=''):
    birth=next((field for field in fields if getattr(field,'system_role','')=='birth_date'),None)
    low,high=age_limits(program,group)
    if birth is None:
        if low is not None or high is not None:
            raise ValidationError({'program':'فرم فاقد فیلد تاریخ تولد موردنیاز است؛ با مدیر تماس بگیرید.'})
        return
    value=answers.get(birth.key)
    if not value:
        if low is not None or high is not None or birth.required:
            raise ValidationError({'answers':{birth.key:'تاریخ تولد برای بررسی شرایط سنی الزامی است.'}})
        return
    try:
        answers[birth.key]=check_birth_date(program,value,group)
    except (ValueError,OverflowError) as exc:
        raise ValidationError({'answers':{birth.key:str(exc)}})
