"""A strict, non-personal projection for possession of a public tracking code."""
from .review import REASONS
from django.utils import timezone
from django.core import signing
from django.conf import settings

LABELS={'awaiting_initial_approval':'در انتظار بررسی ثبت‌نام','awaiting_receipt':'در انتظار پرداخت','awaiting_review':'رسید پرداخت دریافت شد',
        'needs_correction':'نیازمند اصلاح','approved':'ثبت‌نام نهایی شد','rejected':'تأیید نشد','cancelled':'ثبت‌نام لغو شد','expired_initial':'مهلت بررسی به پایان رسید','expired_payment':'مهلت پرداخت به پایان رسید'}
MESSAGES={'awaiting_initial_approval':'درخواست شما ثبت شده است. نتیجه بررسی از طریق پیامک و صفحه پیگیری اعلام خواهد شد.',
          'awaiting_receipt':'برای نهایی شدن ثبت‌نام، یکی از روش‌های پرداخت را انتخاب کنید.',
          'awaiting_review':'رسید پرداخت شما دریافت شد و در انتظار بررسی مسئول ثبت‌نام است.',
          'needs_correction':'برای ادامه ثبت‌نام، توضیحات اعلام‌شده را مشاهده و موارد لازم را اصلاح کنید.',
          'approved':'از همراهی شما خوشحالیم. مشتاق دیدارتان هستیم.','rejected':'برای اطلاع از علت، توضیحات مسئول ثبت‌نام را مشاهده کنید.','cancelled':'این ثبت‌نام دیگر فعال نیست.','expired_initial':'بررسی اولیه ثبت‌نام در مهلت تعیین‌شده انجام نشد.','expired_payment':'مهلت پرداخت ثبت‌نام به پایان رسیده است؛ آزادسازی ظرفیت پس از پردازش سامانه انجام می‌شود.'}


def public_status(registration):
    now = timezone.now()
    payments = list(registration.payments.all())
    approved_payment = next((p for p in payments if p.status == 'approved'), None)
    real_card_receipt = next((p for p in payments if p.status == 'pending' and p.method == 'card' and bool(p.receipt)), None)
    online_inquiry = next((p for p in payments if p.status == 'pending' and p.method == 'online'), None)
    bale_inquiry = next((p for p in payments if p.status == 'pending' and p.method == 'bale' and
                         (p.external_transaction_id or p.error_code in {'awaiting_bale_inquiry', 'inquiry_failed_or_mismatch'})), None)
    if registration.review_state in ['expired_initial','expired_payment']:
        state=registration.review_state
    elif registration.status=='cancelled': state='rejected' if registration.review_state=='rejected' else 'cancelled'
    elif registration.review_state=='awaiting_initial_approval': state=registration.review_state
    elif registration.review_state in ['needs_correction','awaiting_review']: state=registration.review_state
    elif registration.status=='confirmed' or approved_payment: state='approved'
    elif real_card_receipt or online_inquiry or (bale_inquiry and bale_inquiry.external_transaction_id): state='awaiting_review'
    elif registration.payment_deadline and registration.payment_deadline <= now: state='expired_payment'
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
    deadline = registration.payment_deadline if state in {'awaiting_receipt','expired_payment'} else None
    bale_pending = bool(bale_inquiry and bale_inquiry.expires_at and bale_inquiry.expires_at > now)
    bale_guest_grant = ''
    if state == 'awaiting_receipt':
        from payments.bale import configured
        if configured():
            bale_guest_grant = signing.dumps({'registration': str(registration.pk), 'operation': 'bale_start',
                                              'version': registration.tracking_access_version},
                                             salt='payments.bale.guest-start.v1')
    message = MESSAGES[state]
    if state == 'awaiting_receipt' and not registration.program.requires_initial_approval:
        message = 'اطلاعات ثبت‌نام شما ثبت شده است. برای نهایی شدن ثبت‌نام، یکی از روش‌های پرداخت را انتخاب کنید.'
    return {'tracking_code':registration.tracking_code,'program_title':registration.program.title,
            'amount':registration.amount,
            'state':state,'status_label':LABELS[state],'message':message,
            'reason':reason,'details_require_otp':bool(registration.public_message),'actions':actions,
            'deadline':deadline,'expired_at':registration.expired_at,
            'bale_pending_verification': bale_pending,
            'bale_guest_grant': bale_guest_grant}
