"""Audited decisions and restricted corrections on the original registration."""
from copy import deepcopy

from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction, connection, OperationalError
from django.db.models import F
from django.utils import timezone
from datetime import timedelta
from django.views.decorators.debug import sensitive_variables
from rest_framework.exceptions import ValidationError

from programs.capacity import lock_program, resolve_group
from programs.eligibility import validate_registration_age
from programs.models import FormField
from .models import Registration, Attachment
from .validation import validate_answers

REASONS={'invalid_receipt':'رسید پرداخت نامعتبر','wrong_information':'اطلاعات فردی اشتباه',
         'wrong_group':'انتخاب گروه نامناسب','ineligible':'عدم احراز شرایط برنامه','other':'سایر موارد'}
SCOPES=['receipt','answers','group']


def event(registration,action,actor=None,**details):
    registration.review_history=[*registration.review_history,dict(action=action,at=timezone.now().isoformat(),
        actor=actor.pk if actor and actor.is_authenticated else None,**details)]


def locked_registration(pk):
    # Always lock program before registration, including correction transfers.
    if connection.vendor=='sqlite':
        try:
            Registration.objects.filter(pk=pk).update(review_state=F('review_state'))
        except OperationalError as exc:
            if 'locked' in str(exc).lower() or 'busy' in str(exc).lower():
                from programs.capacity import CapacityBusy
                raise CapacityBusy() from exc
            raise
    program_id=Registration.objects.values_list('program_id',flat=True).get(pk=pk)
    program=lock_program(program_id)
    registration=Registration.objects.select_for_update().get(pk=pk)
    return program,registration


def snapshot_fields(registration):
    names={field.name for field in FormField._meta.fields}-{'program'}
    return [FormField(**{key:value for key,value in item.items() if key in names}) for item in registration.form_snapshot]


@transaction.atomic
def decide(*,registration_id,actor,action,reason='',public_message='',internal_note='',scopes=None):
    program,registration=locked_registration(registration_id)
    scopes=list(dict.fromkeys(scopes or []))
    if action in ['correct','reject','cancel']:
        if reason not in REASONS or (reason=='other' and not public_message.strip()):
            raise ValidationError({'reason':'دلیل مشخص انتخاب کنید؛ برای سایر موارد توضیح قابل‌نمایش بنویسید.'})
        message=REASONS[reason]+(' — '+public_message.strip() if public_message.strip() else '')
    else: message=public_message.strip() or 'ثبت‌نام شما تأیید شد.'
    if action=='correct' and registration.review_state=='needs_correction' and set(scopes)==set(registration.correction_scopes) and registration.public_message==message:
        return registration
    if action=='approve':
        if registration.status=='cancelled' or registration.review_state=='needs_correction':
            raise ValidationError('ابتدا باید اصلاحات کاربر دریافت شود؛ ثبت‌نام لغوشده قابل تأیید نیست.')
        if registration.status=='confirmed' and registration.review_state=='approved': return registration
        if registration.program.requires_initial_approval and registration.review_state == 'awaiting_initial_approval':
            if registration.initial_approval_deadline and timezone.now() >= registration.initial_approval_deadline:
                raise ValidationError('مهلت تأیید اولیه این ثبت‌نام تمام شده است.')
            registration.review_state='awaiting_receipt'
            registration.initial_approved_at=timezone.now()
            registration.payment_deadline=registration.initial_approved_at + timedelta(hours=24)
            event(registration,'initial_approved',actor,reason=reason,public_message=message,scopes=scopes)
            registration.public_message=message
            registration.correction_scopes=[]
            registration.save(update_fields=['review_state','initial_approved_at','payment_deadline','public_message','correction_scopes','review_history','updated_at'])
            from .notifications import queue_notification
            queue_notification(registration,f'initial-approved:{registration.initial_approved_at.isoformat()}','initial_approved')
            return registration
        if registration.amount>0 and not registration.payments.filter(status='approved').exists():
            pending=registration.payments.filter(status='pending',method='card').first()
            if not pending: raise ValidationError('رسید معتبر در انتظار بررسی وجود ندارد.')
            from payments.services import review_payment
            review_payment(payment_id=pending.pk,reviewer=actor,approve=True,note=message)
            registration.refresh_from_db()
        registration.status='confirmed'; registration.review_state='approved'
    elif action=='correct':
        if program.requires_initial_approval and registration.review_state=='awaiting_initial_approval':
            raise ValidationError('در مرحله بررسی اولیه، درخواست اصلاح اطلاعات مجاز نیست؛ ثبت‌نام را تأیید اولیه یا رد کنید.')
        if program.requires_initial_approval and registration.review_state=='awaiting_receipt':
            raise ValidationError('تا دریافت رسید، اقدام اصلاحی برای مدیر فعال نیست.')
        if program.requires_initial_approval and registration.initial_approved_at and set(scopes) != {'receipt'}:
            raise ValidationError({'scopes':'پس از تأیید اولیه، فقط اصلاح رسید پرداخت مجاز است.'})
        if registration.status=='cancelled': raise ValidationError('ثبت‌نام نهایی‌شده قابل اصلاح نیست.')
        if not scopes or set(scopes)-set(SCOPES): raise ValidationError({'scopes':'حداقل یک بخش مجاز اصلاح را انتخاب کنید.'})
        if 'group' in scopes and program.capacity_mode!='segmented':
            raise ValidationError({'scopes':'این برنامه گروه ظرفیت تفکیکی ندارد.'})
        if 'receipt' in scopes:
            if registration.amount<=0 or registration.payments.filter(status='approved').exists():
                raise ValidationError({'scopes':'اصلاح رسید برای برنامه رایگان یا پرداخت تأییدشده مجاز نیست؛ پرداخت تأییدشده نیازمند رسیدگی مالی جداگانه است.'})
            registration.payments.filter(status='pending',method='card').update(status='rejected',review_note=message,reviewed_by=actor,reviewed_at=timezone.now())
        registration.review_state='needs_correction'
    elif action in ['reject','cancel']:
        if registration.status=='cancelled': return registration
        registration.status='cancelled'; registration.review_state='rejected' if action=='reject' else ''
        registration.payments.filter(status='pending').update(status='rejected',review_note=message,reviewed_by=actor,reviewed_at=timezone.now())
    else: raise ValidationError({'action':'اقدام معتبر نیست.'})
    event(registration,action,actor,reason=reason,public_message=message,internal_note=internal_note,scopes=scopes)
    registration.public_message=message
    registration.correction_scopes=scopes if action=='correct' else []
    update_fields=['status','review_state','public_message','correction_scopes','review_history','updated_at']
    if action in {'reject','cancel'} and registration.program.requires_initial_approval and registration.review_state in {'awaiting_initial_approval','awaiting_receipt'}:
        registration.initial_approval_deadline=None
        registration.payment_deadline=None
        update_fields += ['initial_approval_deadline','payment_deadline']
    registration.save(update_fields=update_fields)
    from .notifications import queue_notification,approval_key
    kind={'approve':'approved','reject':'rejected','cancel':'cancelled'}.get(action) or ('correct_receipt' if scopes==['receipt'] else 'correct_information')
    key=approval_key(registration) if action=='approve' else f'decision:{len(registration.review_history)}'
    queue_notification(registration,key,kind)
    return registration


@transaction.atomic
@sensitive_variables()
def correct(*,registration_id,actor,answers=None,registration_group=None,receipt=None,uploads=None,otp_grant='',enforce_access=False,**identity):
    program,registration=locked_registration(registration_id)
    if enforce_access:
        from rest_framework.exceptions import PermissionDenied
        from .otp import grant_matches
        if not (actor.is_staff or grant_matches(registration,otp_grant)):
            raise PermissionDenied('مجوز اصلاح این ثبت‌نام معتبر نیست؛ لینک خصوصی ممکن است باطل شده باشد.')
    if registration.review_state!='needs_correction' or registration.status=='cancelled':
        raise ValidationError('درخواست اصلاح فعالی وجود ندارد.')
    allowed=set(registration.correction_scopes)
    fields=snapshot_fields(registration)
    if identity and ('answers' not in allowed or not (registration.full_name and registration.phone) or any(field.profile_source for field in fields)):
        raise ValidationError('اصلاح اطلاعات ثابت این ثبت‌نام مجاز نیست.')
    if (answers is not None or uploads) and 'answers' not in allowed:
        raise ValidationError({'answers':'اصلاح پاسخ‌ها مجاز نشده است.'})
    if registration_group is not None and 'group' not in allowed:
        raise ValidationError({'registration_group':'اصلاح گروه مجاز نشده است.'})
    if receipt is not None and 'receipt' not in allowed:
        raise ValidationError({'receipt':'اصلاح رسید مجاز نشده است.'})
    if receipt is not None:
        from core.validators import validate_upload
        from django.core.exceptions import ValidationError as FileError
        try: validate_upload(receipt)
        except FileError as exc: raise ValidationError({'receipt':exc.messages})
    if 'receipt' in allowed and receipt is None:
        raise ValidationError({'receipt':'رسید اصلاح‌شده را بارگذاری کنید.'})
    if 'answers' in allowed and answers is None:
        raise ValidationError({'answers':'پاسخ‌های اصلاح‌شده را ارسال کنید.'})
    before={'answers':deepcopy(registration.answers),'group':registration.registration_group,
            'identity':{key:getattr(registration,key) for key in ['full_name','phone','email']},
            'attachments':list(registration.attachments.values_list('pk',flat=True))}
    group=registration.registration_group
    if 'group' in allowed:
        group=resolve_group(program,registration_group or group,exclude_registration=registration.pk)
    cleaned=deepcopy(registration.answers)
    uploads=uploads or {}
    if 'answers' in allowed:
        all_uploads=dict(uploads)
        for field in fields:
            if field.kind=='file' and 'file_'+field.key not in all_uploads:
                attachment=registration.attachments.filter(field_key=field.key).order_by('-pk').first()
                if attachment:
                    with attachment.file.open('rb') as stream:
                        all_uploads['file_'+field.key]=SimpleUploadedFile(attachment.original_name,stream.read())
        cleaned=validate_answers(fields,answers,all_uploads)
    if 'answers' in allowed or 'group' in allowed:
        validate_registration_age(program,fields,cleaned,group)
    from .identity import participant_key,check_duplicate
    identity_key=participant_key(fields,cleaned,program.prevent_duplicate_national_id)
    check_duplicate(program,identity_key,fields,exclude=registration.pk)
    files=[]
    try:
        if receipt is not None:
            from payments.services import submit_receipt
            payment=submit_receipt(registration_id=registration.pk,receipt=receipt,for_correction=True)
            files.append(payment.receipt)
        for field in fields:
            upload=uploads.get('file_'+field.key)
            if upload:
                attachment=Attachment.objects.create(registration=registration,field_key=field.key,file=upload,original_name=upload.name[:255])
                files.append(attachment.file)
        registration.participant_key=identity_key
        registration.answers=cleaned; registration.registration_group=group
        for key,value in identity.items(): setattr(registration,key,value)
        if any(field.profile_source for field in fields) and 'answers' in allowed:
            bound={field.profile_source:cleaned.get(field.key,'') for field in fields if field.profile_source}
            registration.full_name=(bound.get('full_name') or ' '.join(bound.get(key,'') for key in ['first_name','last_name']).strip())[:200]
            registration.phone=bound.get('phone_number',''); registration.email=bound.get('email','')
        mobile=next((field for field in fields if field.system_role=='registrant_mobile'),None)
        if mobile and 'answers' in allowed: registration.phone=cleaned[mobile.key]
        if registration.phone!=before['identity']['phone']:
            registration.tracking_access_version+=1
            registration.otp_challenges.filter(consumed_at__isnull=True).update(invalidated_at=timezone.now())
        registration.review_state='awaiting_review'; registration.correction_scopes=[]
        event(registration,'resubmit',actor,before=before,after={'answers':cleaned,'group':group,'identity':{key:getattr(registration,key) for key in ['full_name','phone','email']}},public_message='اصلاحات دریافت شد و در انتظار بررسی مدیر است.')
        registration.public_message='اصلاحات دریافت شد و در انتظار بررسی مدیر است.'
        registration.save(update_fields=['participant_key','answers','registration_group','full_name','phone','email','review_state','correction_scopes','public_message','review_history','tracking_access_version','updated_at'])
        if receipt is not None:
            from .notifications import queue_notification
            queue_notification(registration,f'receipt:{payment.pk}','receipt_received')
    except Exception:
        for file in files: file.delete(save=False)
        raise
    return registration

