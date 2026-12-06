"""Delivery is replaceable; generation, expiry and verification live in otp.py."""
from abc import ABC, abstractmethod
import sys

from django.conf import settings
from django.utils.module_loading import import_string
from rest_framework.exceptions import APIException
from django.views.decorators.debug import sensitive_variables


class OTPUnavailable(APIException):
    status_code=503
    default_detail='ارسال پیام فعلاً در دسترس نیست؛ کمی بعد دوباره تلاش کنید.'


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


def get_provider():
    try:
        name=settings.OTP_PROVIDER
        if name=='console': provider=DevelopmentConsoleProvider()
        elif name and '.' in name: provider=import_string(name)()
        else: raise OTPUnavailable()
        if not isinstance(provider,SMSProvider): raise OTPUnavailable()
        provider.check_available()
        return provider
    except OTPUnavailable: raise
    except Exception: raise OTPUnavailable() from None
