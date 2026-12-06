"""Shared form metadata, safe definition validation and immutable snapshots."""
import hashlib
import json
from datetime import date
from decimal import Decimal, InvalidOperation

DISPLAY_KINDS = {'page_break', 'section_heading', 'static_text', 'rules', 'divider'}
LIMITS = {'text_length':500,'textarea_length':10000,'number_abs':10**15,'decimal_places':6,
          'file_bytes':5*1024*1024,'file_extensions':['jpg','jpeg','png','webp','pdf'],
          'profile_lengths':{'first_name':100,'last_name':100,'full_name':200,'phone_number':20,'email':254}}


def validate_definition_field(field):
    if field.system_role and field.kind!={'birth_date':'date','registrant_mobile':'phone','national_id':'text'}.get(field.system_role):
        raise ValueError('نوع فیلد با کاربرد سیستمی سازگار نیست؛ تاریخ تولد از نوع تاریخ، موبایل از نوع شماره تماس و کد ملی از نوع متن کوتاه باشد.')
    if field.system_role=='national_id' and (field.profile_source or not isinstance(field.validation,dict) or field.validation.get('min_length',0)>10 or field.validation.get('max_length',10)<10):
        raise ValueError('فیلد کد ملی باید متن ده‌رقمی و بدون اتصال به نام یا اطلاعات پروفایل باشد.')
    compatible={'first_name':{'text'},'last_name':{'text'},'full_name':{'text'},'phone_number':{'phone'},'email':{'email'}}
    if field.profile_source and field.kind not in compatible.get(field.profile_source,set()):
        raise ValueError('اتصال پروفایل با نوع فیلد سازگار نیست.')
    rules = field.validation
    if not isinstance(rules, dict):
        raise ValueError('محدودیت‌ها باید یک شیء باشند.')
    permitted = {
        'text':{'min_length','max_length'}, 'textarea':{'min_length','max_length'},
        'email':{'min_length','max_length'}, 'phone':{'min_length','max_length'},
        'integer':{'min','max'}, 'decimal':{'min','max'}, 'date':{'min_date','max_date'},
        'multiselect':{'min_choices','max_choices'},
    }.get(field.kind,set())
    if set(rules)-permitted:
        raise ValueError('محدودیت با نوع این فیلد سازگار نیست.')
    if len(field.content)>20000:
        raise ValueError('متن بلوک باید حداکثر ۲۰۰۰۰ نویسه باشد.')
    if field.rules_key and field.kind!='acceptance':
        raise ValueError('ارتباط با قوانین فقط برای پذیرش قوانین مجاز است.')
    for key,value in rules.items():
        if key in {'min_date','max_date'}:
            if not isinstance(value,str) or date.fromisoformat(value).isoformat()!=value:
                raise ValueError('محدودیت تاریخ باید به صورت YYYY-MM-DD باشد.')
        elif key in {'min','max'}:
            number=Decimal(str(value))
            if isinstance(value,bool) or not number.is_finite() or abs(number)>LIMITS['number_abs']:
                raise ValueError('محدوده عدد معتبر نیست.')
            if field.kind=='integer' and number!=number.to_integral_value():
                raise ValueError('محدوده عدد صحیح باید صحیح باشد.')
        else:
            if type(value) is not int or value<0:
                raise ValueError('محدودیت طول و تعداد باید عدد صحیح نامنفی باشد.')
            maximum=(LIMITS['textarea_length'] if field.kind=='textarea' else LIMITS['text_length']) if 'length' in key else len(field.choices)
            if 'length' in key:
                maximum=min(maximum,LIMITS['profile_lengths'].get(field.profile_source,maximum))
            if value>maximum:
                raise ValueError('محدودیت از حداکثر مجاز بیشتر است.')
    for low,high in [('min','max'),('min_date','max_date'),('min_length','max_length'),('min_choices','max_choices')]:
        if low in rules and high in rules:
            a,b=(Decimal(str(rules[low])),Decimal(str(rules[high]))) if low=='min' else (rules[low],rules[high])
            if a>b: raise ValueError('حداقل نباید از حداکثر بیشتر باشد.')


def validate_layout(fields):
    by_key={field['key']:field for field in fields}
    for field in fields:
        if field['kind']=='acceptance':
            related=by_key.get(field.get('rules_key'))
            if not related or related['kind']!='rules' or not related.get('content','').strip():
                raise ValueError('برای پذیرش قوانین، یک بلوک قوانین فعال و دارای متن انتخاب کنید.')


def form_snapshot(fields):
    definitions=[dict(id=f.pk,key=f.key,label=f.label,kind=f.kind,required=f.required,
                      choices=f.choices,help_text=f.help_text,position=f.position,content=f.content,
                      rules_key=f.rules_key,validation=f.validation,profile_source=f.profile_source,system_role=f.system_role) for f in fields]
    rules={item['key']:item['content'] for item in definitions if item['kind']=='rules'}
    page=0; title='اطلاعات ثبت‌نام'
    for index,item in enumerate(definitions):
        if item['kind']=='page_break':
            if index: page+=1
            title=item['label']
        item.update(page_index=page,page_title=title)
        text=rules.get(item['rules_key']) if item['kind']=='acceptance' else item['content'] if item['kind']=='rules' else None
        if text is not None:
            item['rules_text']=text
            item['rules_version']=hashlib.sha256(text.encode()).hexdigest()
    return definitions


def form_revision(fields, *, legacy_identity_fields=False):
    definition={'fields':form_snapshot(fields),'legacy_identity_fields':legacy_identity_fields}
    return hashlib.sha256(json.dumps(definition,sort_keys=True,ensure_ascii=True).encode()).hexdigest()
