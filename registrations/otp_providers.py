"""Delivery is replaceable; generation, expiry and verification live in otp.py."""
from abc import ABC, abstractmethod
import json
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.conf import settings
from django.utils.module_loading import import_string
from rest_framework.exceptions import APIException
from django.views.decorators.debug import sensitive_variables


class OTPUnavailable(APIException):
    status_code=503
    default_detail='ارسال پیام فعلاً در دسترس نیست؛ کمی بعد دوباره تلاش کنید.'


class SMSDeliveryPermanent(Exception):
    pass


class SMSDeliveryUnknown(Exception):
    pass


class SMSProvider(ABC):
    def send_message(self,*,mobile,text,event_id):
        """Future adapters must forward event_id as their idempotency key."""
        raise OTPUnavailable()
    def check_available(self):
        """Real providers must validate configuration without sending messages."""

    @abstractmethod
    def send(self,*,mobile,code,challenge_id,expires_in):
        raise NotImplementedError


class DevelopmentConsoleProvider(SMSProvider):
    def send_message(self,*,mobile,text,event_id):
        self.check_available()
        print(f'[Development registration notification] event={event_id}\n{text}',flush=True)
    def check_available(self):
        if not (settings.DEBUG and settings.OTP_PROVIDER=='console' and settings.DJANGO_ENV=='development' and settings.OTP_DEVELOPMENT_EXPLICIT):
            raise OTPUnavailable()
        # Windows development terminals may otherwise reject Persian text.
        if hasattr(sys.stdout,'reconfigure') and sys.stdout.encoding.lower().replace('-','')!='utf8':
            sys.stdout.reconfigure(encoding='utf-8')

    @sensitive_variables()
    def send(self,*,mobile,code,challenge_id,expires_in):
        self.check_available()
        print(f'[Development registration OTP] challenge={challenge_id} code={code} expires_in={expires_in}s',flush=True)


OTP_SMS_TEMPLATE = 'مسجدالمهدی\nکد تأیید شما: {code}\nاعتبار: {minutes} دقیقه'


class KavenegarProvider(SMSProvider):
    endpoint = 'https://api.kavenegar.com/v1/{api_key}/sms/send.json'

    def check_available(self):
        if not settings.KAVENEGAR_API_KEY:
            raise OTPUnavailable()

    @sensitive_variables('text')
    def _send_text(self,*,mobile,text,notification=False):
        self.check_available()
        values = {'receptor': mobile, 'message': text}
        if settings.KAVENEGAR_SENDER:
            values['sender'] = settings.KAVENEGAR_SENDER
        request = Request(
            self.endpoint.format(api_key=settings.KAVENEGAR_API_KEY),
            data=urlencode(values).encode('utf-8'),
            headers={'Accept': 'application/json', 'Content-Type': 'application/x-www-form-urlencoded'},
            method='POST',
        )
        try:
            with urlopen(request, timeout=settings.KAVENEGAR_TIMEOUT) as response:
                if response.status != 200:
                    raise OTPUnavailable()
                payload = json.loads(response.read().decode('utf-8'))
        except HTTPError as exc:
            if notification and exc.code < 500:
                raise SMSDeliveryPermanent() from None
            raise OTPUnavailable() from None
        except (URLError, TimeoutError, OSError):
            if notification:
                raise SMSDeliveryUnknown() from None
            raise OTPUnavailable() from None
        except ValueError:
            if notification:
                raise SMSDeliveryPermanent() from None
            raise OTPUnavailable() from None
        envelope = payload[0] if isinstance(payload, list) and payload and isinstance(payload[0], dict) else payload
        return_data = envelope.get('return') if isinstance(envelope, dict) else None
        if not isinstance(return_data, dict) or return_data.get('status') != 200:
            if notification:
                raise SMSDeliveryPermanent()
            raise OTPUnavailable()

    def send_message(self,*,mobile,text,event_id):
        # Kavenegar has no idempotency key on the ordinary SMS endpoint.
        # Local outbox CAS protects against duplicate delivery claims.
        self._send_text(mobile=mobile,text=text,notification=True)

    @sensitive_variables('code')
    def send(self,*,mobile,code,challenge_id,expires_in):
        message = OTP_SMS_TEMPLATE.format(code=code, minutes=max(1, int(expires_in // 60)))
        self._send_text(mobile=mobile,text=message)


def get_provider():
    try:
        name=settings.OTP_PROVIDER
        if name=='console': provider=DevelopmentConsoleProvider()
        elif name=='kavenegar': provider=KavenegarProvider()
        elif name and '.' in name: provider=import_string(name)()
        else: raise OTPUnavailable()
        if not isinstance(provider,SMSProvider): raise OTPUnavailable()
        provider.check_available()
        return provider
    except OTPUnavailable: raise
    except Exception: raise OTPUnavailable() from None
