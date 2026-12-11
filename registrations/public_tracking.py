"""A strict, non-personal projection for possession of a public tracking code."""
from .review import REASONS
from django.utils import timezone
from django.core import signing
from django.conf import settings

LABELS={'awaiting_initial_approval':'در انتظار تأیید اولیه مدیر','awaiting_receipt':'در انتظار پرداخت و ارسال رسید','awaiting_review':'در انتظار بررسی مدیر',
        'needs_correction':'نیازمند اصلاح','approved':'تأییدشده','rejected':'ردشده','cancelled':'لغوشده','expired_initial':'منقضی؛ بدون تأیید اولیه','expired_payment':'منقضی؛ بدون ارسال رسید'}
MESSAGES={'awaiting_initial_approval':'درخواست شما ثبت شده و در انتظار بررسی اولیه مسئول مسجد است. نتیجه پس از بررسی اعلام خواهد شد.',
          'awaiting_receipt':'اطلاعات شما ثبت شد، اما ثبت‌نام هنوز نهایی نشده است. برای ادامه، هزینه برنامه را پرداخت و رسید را ارسال کنید.',
          'awaiting_review':'درخواست شما در انتظار بررسی مسئول کانون است.',
          'needs_correction':'مسئول کانون درخواست اصلاح داده است؛ بخش مشخص‌شده را پس از تأیید موبایل اصلاح کنید.',
          'approved':'ثبت‌نام شما تأیید شده است.','rejected':'ثبت‌نام شما رد شده است.','cancelled':'این ثبت‌نام لغو شده است.','expired_initial':'مهلت تصمیم اولیه مدیر به پایان رسید و ظرفیت آزاد شد.','expired_payment':'مهلت ارسال رسید به پایان رسید و ظرفیت آزاد شد.'}


def public_status(registration):
    if registration.review_state in ['expired_initial','expired_payment']:
        state=registration.review_state
    elif registration.status=='cancelled': state='rejected' if registration.review_state=='rejected' else 'cancelled'
    elif registration.review_state=='awaiting_initial_approval': state=registration.review_state
    elif registration.review_state in ['needs_correction','awaiting_review']: state=registration.review_state
    elif registration.status=='confirmed': state='approved'
    elif registration.payments.filter(status='pending', method='card').exists(): state='awaiting_review'
    else: state='awaiting_receipt'
    actions=[]
    if state=='awaiting_receipt': actions=[{'key':'receipt','label':'ارسال رسید'}]
    elif state=='needs_correction':
        actions=[{'key':key,'label':label} for key,label in [('receipt','اصلاح رسید'),('answers','اصلاح اطلاعات'),('group','اصلاح گروه')]
                 if key in registration.correction_scopes]
    reason=''
    if state in ['needs_correction','rejected','cancelled']:
        expected={'needs_correction':['correct'],'rejected':['reject'],'cancelled':['cancel']}[state]
        decision=next((item for item in reversed(registration.review_history) if item.get('action') in expected),{})
        # Never return free text: names, diagnoses, account numbers or other
        # sensitive details can occur in messages written for the verified owner.
        reason=REASONS.get(decision.get('reason'),'')
        if not reason and state=='needs_correction' and registration.correction_scopes==['receipt']:
            reason=REASONS['invalid_receipt']
    deadline = registration.payment_deadline if state=='awaiting_receipt' else None
    bale_pending = registration.payments.filter(status='pending', method='bale', expires_at__gt=timezone.now()).exists()
    bale_guest_grant = ''
    if state == 'awaiting_receipt':
        from payments.bale import configured
        if configured():
            bale_guest_grant = signing.dumps({'registration': str(registration.pk), 'operation': 'bale_start',
                                              'version': registration.tracking_access_version},
                                             salt='payments.bale.guest-start.v1')
    return {'tracking_code':registration.tracking_code,'program_title':registration.program.title,
            'amount':registration.amount,
            'state':state,'status_label':LABELS[state],'message':MESSAGES[state],
            'reason':reason,'details_require_otp':bool(registration.public_message),'actions':actions,
            'deadline':deadline,'expired_at':registration.expired_at,
            'bale_pending_verification': bool(bale_pending and any(p.error_code in {'awaiting_bale_inquiry','inquiry_failed_or_mismatch'} for p in registration.payments.filter(method='bale', status='pending'))),
            'bale_guest_grant': bale_guest_grant}
