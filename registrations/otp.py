from datetime import timedelta
from math import ceil
import secrets

from django.conf import settings
from django.core import signing
from django.db import transaction, connection
from django.db.models import F, Q
from django.utils import timezone
from django.utils.crypto import salted_hmac, constant_time_compare
from django.views.decorators.debug import sensitive_variables
from rest_framework.exceptions import ValidationError, Throttled

from .models import Registration, OTPChallenge
from .mobile import normalize_mobile
from .otp_providers import get_provider, OTPUnavailable

TTL=120
RESEND=60
MAX_ATTEMPTS=5
MOBILE_SCOPE_WINDOW=15*60
MOBILE_SCOPE_LIMIT=5
IP_WINDOW=60*60
IP_LIMIT=20
SALT='registrations.otp.access.v1'


class OTPRateLimited(Throttled):
    def __init__(self,wait,message,code):
        super().__init__(wait=max(1,ceil(wait)))
        self.detail={'detail':message,'code':code}


def digest(kind,value):
    return salted_hmac('registrations.otp.'+kind,str(value),algorithm='sha256').hexdigest()


def cookie_name(registration_id):
    return 'registration_otp_token_'+str(registration_id).replace('-','')


def grant_matches(registration,grant):
    try:
        data=signing.loads(grant,salt=SALT,max_age=settings.OTP_ACCESS_SECONDS)
        return (data['registration']==str(registration.pk) and data['version']==registration.tracking_access_version
                and constant_time_compare(data['mobile'],digest('mobile',normalize_mobile(registration.phone))))
    except (signing.BadSignature,ValueError,KeyError,TypeError): return False


def has_otp_access(request,registration):
    return grant_matches(registration,request.COOKIES.get(cookie_name(registration.pk),''))


def lock_request_axes(code,axes):
    if connection.vendor=='sqlite':
        Registration.objects.filter(tracking_code=code).update(tracking_access_version=F('tracking_access_version'))
    elif connection.vendor=='postgresql':
        # Serialize shared phone/IP/code limits across workers without a new
        # rate-counter model. Lock in a deterministic order to avoid deadlocks.
        with connection.cursor() as cursor:
            for value in sorted(axes):
                key=int(value[:16],16); key=key-(1<<64) if key>=1<<63 else key
                cursor.execute('SELECT pg_advisory_xact_lock(%s)',[key])
    else:
        # Do not silently weaken cross-worker limits on an untested backend.
        raise OTPUnavailable()


@transaction.atomic
@sensitive_variables()
def request_otp(*,tracking_code,mobile,ip,previous_challenge=None):
    provider=get_provider()  # Uniform, controlled failure even for unknown pairs.
    try: normalized=normalize_mobile(mobile)
    except ValueError:
        raise ValidationError({'mobile':'شماره موبایل ایران را به‌درستی وارد کنید.','code':'invalid_mobile'})
    phone_key=digest('mobile',normalized); ip_key=digest('ip',ip); scope_key=digest('scope',tracking_code)
    lock_request_axes(tracking_code,[phone_key,ip_key,scope_key])
    now=timezone.now()
    if previous_challenge is not None and not OTPChallenge.objects.filter(pk=previous_challenge,mobile_digest=phone_key,scope_digest=scope_key).exists():
        raise ValidationError({'detail':'درخواست ارسال مجدد معتبر نیست؛ کد پیگیری و شماره را دوباره وارد کنید.'})
    recent=OTPChallenge.objects.filter(registration__isnull=False,created_at__gt=now-timedelta(seconds=RESEND)).filter(Q(mobile_digest=phone_key)|Q(scope_digest=scope_key))
    latest=recent.order_by('-created_at').first()
    if latest:
        wait=max(1,ceil((latest.created_at+timedelta(seconds=RESEND)-now).total_seconds()))
        raise OTPRateLimited(wait,f'برای ارسال مجدد {wait} ثانیه دیگر صبر کنید. فاصله ارسال‌ها حداقل ۶۰ ثانیه است.','otp_resend_wait')
    mobile_scope_window=OTPChallenge.objects.filter(registration__isnull=False,created_at__gt=now-timedelta(seconds=MOBILE_SCOPE_WINDOW))
    waits=[]
    for key,value,limit,window in [
        ('mobile_digest',phone_key,MOBILE_SCOPE_LIMIT,MOBILE_SCOPE_WINDOW),
        ('scope_digest',scope_key,MOBILE_SCOPE_LIMIT,MOBILE_SCOPE_WINDOW),
        ('ip_digest',ip_key,IP_LIMIT,IP_WINDOW),
    ]:
        windowed=mobile_scope_window if window==MOBILE_SCOPE_WINDOW else OTPChallenge.objects.filter(registration__isnull=False,created_at__gt=now-timedelta(seconds=window))
        rows=windowed.filter(**{key:value}).order_by('-created_at')
        if rows.count()>=limit:
            waits.append((rows[limit-1].created_at+timedelta(seconds=window)-now).total_seconds())
    if waits:
        raise OTPRateLimited(max(waits),'سهمیه ارسال کد تأیید در این بازه تکمیل شده است؛ پس از پایان مهلت نمایش‌داده‌شده دوباره تلاش کنید.','otp_send_quota')
    registration=Registration.objects.select_for_update().filter(tracking_code=tracking_code).first()
    try: valid=registration is not None and constant_time_compare(normalize_mobile(registration.phone),normalized)
    except ValueError: valid=False
    if not valid:
        raise ValidationError({'detail':'کد پیگیری و شماره موبایل را بررسی کنید؛ امکان ارسال کد تأیید وجود ندارد.','code':'otp_contact_mismatch'})
    previous=OTPChallenge.objects.filter(consumed_at__isnull=True,invalidated_at__isnull=True)
    previous=previous.filter(registration=registration) if registration else previous.filter(registration__isnull=True,mobile_digest=phone_key,scope_digest=scope_key)
    previous.update(invalidated_at=now)
    challenge=OTPChallenge(registration=registration,mobile_digest=phone_key,ip_digest=ip_key,scope_digest=scope_key,expires_at=now+timedelta(seconds=TTL))
    code=f'{secrets.randbelow(10**6):06d}'
    challenge.code_hash=digest('challenge:'+str(challenge.pk),code)
    challenge.save()
    if registration:
        try: provider.send(mobile=normalized,code=code,challenge_id=challenge.pk,expires_in=TTL)
        except Exception: raise OTPUnavailable() from None
    return challenge


@sensitive_variables()
def verify_otp(*,challenge_id,code):
    result=None
    error='کد تأیید نامعتبر است؛ کد شش‌رقمی را دوباره بررسی کنید.'
    with transaction.atomic():
        if connection.vendor=='sqlite':
            OTPChallenge.objects.filter(pk=challenge_id).update(attempts=F('attempts'))
        challenge=OTPChallenge.objects.select_for_update().filter(pk=challenge_id).first()
        now=timezone.now()
        if challenge:
            if challenge.consumed_at is not None: error='این کد تأیید قبلاً مصرف شده است؛ برای ورود مجدد کد تازه درخواست کنید.'
            elif challenge.attempts>=MAX_ATTEMPTS: error='پنج تلاش ناموفق انجام شده است؛ کد تأیید تازه درخواست کنید.'
            elif challenge.invalidated_at is not None: error='این کد باطل شده است؛ آخرین کد تأیید ارسال‌شده را وارد کنید.'
            elif challenge.expires_at<=now: error='اعتبار دو دقیقه‌ای کد تأیید تمام شده است؛ کد تازه درخواست کنید.'
        if challenge and challenge.consumed_at is None and challenge.invalidated_at is None and challenge.expires_at>now and challenge.attempts<MAX_ATTEMPTS:
            challenge.attempts+=1
            expected=digest('challenge:'+str(challenge.pk),code)
            if challenge.registration_id and constant_time_compare(challenge.code_hash,expected):
                registration=Registration.objects.get(pk=challenge.registration_id)
                # A correction may have changed the contact since issuance.
                try: same_phone=constant_time_compare(challenge.mobile_digest,digest('mobile',normalize_mobile(registration.phone)))
                except ValueError: same_phone=False
                if same_phone:
                    challenge.consumed_at=now
                    grant=signing.dumps({'registration':str(registration.pk),'mobile':challenge.mobile_digest,
                        'version':registration.tracking_access_version,'challenge':str(challenge.pk)},salt=SALT)
                    result=(registration,grant)
            if challenge.attempts>=MAX_ATTEMPTS and not result:
                challenge.invalidated_at=now
                error='پنج تلاش ناموفق انجام شده است؛ کد تأیید تازه درخواست کنید.'
            challenge.save(update_fields=['attempts','consumed_at','invalidated_at'])
    # Raise after commit so failed-attempt counters can never be rolled back.
    if result is None: raise ValidationError({'otp':error})
    return result
