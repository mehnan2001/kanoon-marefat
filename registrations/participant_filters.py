"""Read-only staff projections and filters over each registration's own snapshot."""
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo
import re
from django.db import models
from django.db.models import Q, F, Value, Case, When, Exists, OuterRef, Count
from django.db.utils import NotSupportedError
from rest_framework import serializers
from payments.models import Payment
from django.db.models.functions import Replace, Coalesce, Cast

IDENTITIES={'name','mobile','national_id'}
NAME_SOURCES={'full_name','first_name','last_name'}
DIGITS=str.maketrans('۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩','01234567890123456789')


def mobile_search_value(value):
    """Read-only normalization, including prefixes of international numbers."""
    value=re.sub(r'[\s+()\-\u200c]','',str(value or '').translate(DIGITS))
    if not value or not value.isascii() or not value.isdigit(): return ''
    if value.startswith('00989'): value='0'+value[4:]
    elif value.startswith('989'): value='0'+value[2:]
    return value


def registration_mobile(row):
    fields=[field for field in row.form_snapshot if isinstance(field,dict)]
    candidates=[]
    for attribute,value in [('system_role','registrant_mobile'),('profile_source','phone_number')]:
        field=next((field for field in fields if field.get(attribute)==value),None)
        if field: candidates.append(row.answers.get(field.get('key')))
    legacy=[field for field in fields if field.get('kind')=='phone']
    if len(legacy)==1: candidates.append(row.answers.get(legacy[0].get('key')))
    candidates.extend(row.answers.get(key) for key in ['phone','mobile','phone_number'])
    candidates.append(row.phone)
    # An explicit form response wins over an inconsistent compatibility column.
    raw=next((value for value in candidates if value is not None and str(value).strip()),None)
    return None if raw is None else mobile_search_value(raw) or str(raw)


def participant_identity(row):
    result={};names={}
    for field in row.form_snapshot:
        if not isinstance(field,dict): continue
        value=row.answers.get(field.get('key'))
        role=field.get('system_role');source=field.get('profile_source')
        if role=='national_id': result.setdefault('national_id','' if value is None else str(value))
        if source in NAME_SOURCES: names.setdefault(source,'' if value is None else str(value))
    if names: result['name']=names.get('full_name') or ' '.join(names.get(key,'') for key in ['first_name','last_name']).strip()
    mobile=registration_mobile(row)
    if mobile is not None: result['mobile']=mobile
    return result


class SnapshotValue(models.Func):
    """A scalar read from a designated snapshot field; no current-form guessing."""
    output_field=models.CharField()

    def __init__(self,attribute,value):
        self.attribute=attribute;self.value=value
        super().__init__(F('form_snapshot'),F('answers'))

    def as_sql(self,compiler,connection,**extra):
        snapshot,sparams=compiler.compile(self.source_expressions[0])
        answers,aparams=compiler.compile(self.source_expressions[1])
        if connection.vendor=='sqlite':
            sql=f"(SELECT NULLIF(CAST(json_extract({answers}, '$.\"' || json_extract(item.value, '$.key') || '\"') AS TEXT),'') FROM json_each({snapshot}) AS item WHERE json_extract(item.value, '$.{self.attribute}')=%s LIMIT 1)"
            return sql,[*aparams,*sparams,self.value]
        if connection.vendor=='postgresql':
            sql=f"(SELECT NULLIF({answers} ->> (item.value ->> 'key'),'') FROM jsonb_array_elements({snapshot}) AS item(value) WHERE item.value ->> '{self.attribute}'=%s LIMIT 1)"
            return sql,[*aparams,*sparams,self.value]
        raise NotSupportedError('Snapshot identity search requires SQLite or PostgreSQL.')


class RegistrationMobile(models.Func):
    """Same priority as registration_mobile, resolved within each DB row."""
    output_field=models.CharField()

    def __init__(self):
        super().__init__(F('form_snapshot'),F('answers'),F('phone'))

    def as_sql(self,compiler,connection,**extra):
        snapshot,sp=compiler.compile(self.source_expressions[0])
        answers,ap=compiler.compile(self.source_expressions[1])
        phone,pp=compiler.compile(self.source_expressions[2])
        params=[];candidates=[]
        for attribute,value in [('system_role','registrant_mobile'),('profile_source','phone_number'),('kind','phone')]:
            if connection.vendor=='sqlite':
                scalar=f"NULLIF(CAST(json_extract({answers}, '$.\"' || json_extract(item.value, '$.key') || '\"') AS TEXT),'')"
                source=f"json_each({snapshot}) AS item"
                condition=f"json_extract(item.value, '$.{attribute}')=%s"
            elif connection.vendor=='postgresql':
                scalar=f"NULLIF({answers} ->> (item.value ->> 'key'),'')"
                source=f"jsonb_array_elements({snapshot}) AS item(value)"
                condition=f"item.value ->> '{attribute}'=%s"
            else: raise NotSupportedError('Mobile search requires SQLite or PostgreSQL.')
            if attribute=='kind':
                # Several phone questions may include an emergency contact:
                # do not guess which one belongs to the registrant.
                condition+=f" AND (SELECT COUNT(*) FROM {source} WHERE {condition})=1"
                candidates.append(f'(SELECT {scalar} FROM {source} WHERE {condition} LIMIT 1)')
                params.extend([*ap,*sp,value,*sp,value])
            else:
                candidates.append(f'(SELECT {scalar} FROM {source} WHERE {condition} LIMIT 1)')
                params.extend([*ap,*sp,value])
        for key in ['phone','mobile','phone_number']:
            candidates.append(f"NULLIF(CAST(json_extract({answers}, '$.{key}') AS TEXT),'')" if connection.vendor=='sqlite' else f"NULLIF({answers} ->> '{key}','')")
            params.extend(ap)
        candidates.append(phone);params.extend(pp)
        return 'COALESCE('+','.join(candidates)+')',params


def normalized_mobile_expression():
    value=RegistrationMobile()
    for old,new in zip('۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩','01234567890123456789'):
        value=Replace(value,Value(old),Value(new))
    for char in ['+',' ','-','(',')','\t','\n','\r','\u00a0','\u200c']:
        value=Replace(value,Value(char),Value(''))
    # Searching the subscriber digits also matches local/international stored
    # formats; the country prefix is normalized on the query, not by mutation.
    return value


def mobile_condition(phone):
    local=Q(identity_mobile__icontains=phone)
    if phone.startswith('09'):
        international=Q(identity_mobile__startswith='989')|Q(identity_mobile__startswith='00989')
        local |= international & Q(identity_mobile__icontains=phone[1:])
    return local


class ParticipantFilters(serializers.Serializer):
    program=serializers.IntegerField(min_value=1,required=False)
    registration_group=serializers.ChoiceField(choices=['women','men'],required=False)
    status=serializers.ChoiceField(choices=['confirmed','awaiting_payment','cancelled'],required=False)
    review_state=serializers.ChoiceField(choices=['approved','awaiting_initial_approval','awaiting_review','needs_correction','rejected','cancelled','awaiting_receipt','expired_initial','expired_payment'],required=False)
    payment_state=serializers.ChoiceField(choices=['free','approved','pending','rejected','awaiting_receipt'],required=False)
    date_from=serializers.DateField(required=False)
    date_to=serializers.DateField(required=False)
    search=serializers.CharField(required=False,allow_blank=True,max_length=200)

    def validate(self,attrs):
        if attrs.get('date_from') and attrs.get('date_to') and attrs['date_from']>attrs['date_to']:
            raise serializers.ValidationError({'date_to':'پایان بازه نباید قبل از شروع آن باشد.'})
        return attrs


def with_states(queryset):
    payments=Payment.objects.filter(registration_id=OuterRef('pk'))
    queryset=queryset.annotate(_paid=Exists(payments.filter(status='approved')),_pending=Exists(payments.filter(status='pending')),_rejected=Exists(payments.filter(status='rejected')))
    return queryset.annotate(
        management_payment_state=Case(When(amount__lte=0,then=Value('free')),When(_paid=True,then=Value('approved')),When(_pending=True,then=Value('pending')),When(_rejected=True,then=Value('rejected')),default=Value('awaiting_receipt'),output_field=models.CharField()),
    management_state=Case(When(review_state__in=['expired_initial','expired_payment'],then=F('review_state')),When(status='cancelled',review_state='rejected',then=Value('rejected')),When(status='cancelled',then=Value('cancelled')),When(review_state__in=['awaiting_initial_approval','needs_correction','awaiting_review','awaiting_receipt'],then=F('review_state')),When(status='confirmed',then=Value('approved')),When(_pending=True,then=Value('awaiting_review')),default=Value('awaiting_receipt'),output_field=models.CharField()))


def filter_participants(queryset,data):
    for key in ['status','registration_group']:
        if key in data: queryset=queryset.filter(**{key:data[key]})
    if 'review_state' in data: queryset=queryset.filter(management_state=data['review_state'])
    if 'payment_state' in data: queryset=queryset.filter(management_payment_state=data['payment_state'])
    zone=ZoneInfo('Asia/Tehran')
    if 'date_from' in data: queryset=queryset.filter(created_at__gte=datetime.combine(data['date_from'],time.min,zone))
    if 'date_to' in data: queryset=queryset.filter(created_at__lte=datetime.combine(data['date_to'],time.max,zone))
    search=data.get('search','').translate(DIGITS)
    if search:
        aliases={'identity_mobile':normalized_mobile_expression(),'identity_national':SnapshotValue('system_role','national_id'),
                 **{'identity_'+key:SnapshotValue('profile_source',key) for key in NAME_SOURCES}}
        queryset=queryset.alias(**aliases)
        combined=Q()
        for term in search.split():
            condition=Q(tracking_code__icontains=term)
            for key in aliases:
                if key!='identity_mobile': condition|=Q(**{key+'__icontains':term})
            phone=mobile_search_value(term)
            if phone: condition|=mobile_condition(phone)
            combined &= condition
        phone=mobile_search_value(search)
        if phone: combined |= mobile_condition(phone)
        queryset=queryset.filter(combined)
    return queryset


def participant_summary(scope):
    return scope.aggregate(total=Count('pk'),approved=Count('pk',filter=Q(management_state='approved')),
        awaiting_review=Count('pk',filter=Q(management_state='awaiting_review')),needs_correction=Count('pk',filter=Q(management_state='needs_correction')))
