"""Gateway adapters must verify with the provider, never trust callback parameters.

All amounts at this boundary are in toman. An adapter for a rial-based provider
must convert exactly once, on both the initiation and verification paths.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from decimal import Decimal

from django.conf import settings
from django.utils.module_loading import import_string
from rest_framework.exceptions import APIException


class GatewayUnavailable(APIException):
    status_code = 503
    default_detail = 'درگاه آنلاین هنوز فعال نشده است؛ از کارت‌به‌کارت استفاده کنید.'


@dataclass(frozen=True)
class GatewaySession:
    authority: str
    redirect_url: str


@dataclass(frozen=True)
class VerifiedPayment:
    authority: str
    amount: Decimal
    reference: str


class BaseGateway(ABC):
    @abstractmethod
    def start(self, *, amount, callback_url, payment_id) -> GatewaySession:
        """Create a provider session using the server-side amount."""

    @abstractmethod
    def verify(self, *, authority, amount) -> VerifiedPayment:
        """Query the provider server-to-server; raise on failure or uncertainty."""


def get_gateway(path=None):
    path = path or settings.PAYMENT_GATEWAY_BACKEND
    if not path:
        raise GatewayUnavailable()
    backend = import_string(path)()
    if not isinstance(backend, BaseGateway):
        raise GatewayUnavailable('پیکربندی درگاه معتبر نیست.')
    return backend
