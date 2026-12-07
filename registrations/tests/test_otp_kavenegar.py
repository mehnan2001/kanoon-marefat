import json
from unittest.mock import patch
from urllib.parse import parse_qs

from django.test import SimpleTestCase, override_settings

from registrations.otp_providers import KavenegarProvider, OTPUnavailable


class FakeResponse:
    status = 200

    def __init__(self, payload):
        self.payload = json.dumps(payload).encode('utf-8')

    def __enter__(self): return self
    def __exit__(self, *args): return False
    def read(self): return self.payload


@override_settings(KAVENEGAR_API_KEY='test-key', KAVENEGAR_SENDER='10004346', KAVENEGAR_TIMEOUT=3)
class KavenegarProviderTests(SimpleTestCase):
    def test_send_uses_plain_sms_endpoint_and_checks_success_status(self):
        payload = [{'return': {'status': 200, 'message': 'خاطر جمع'},
                    'entries': [{'status': 5, 'messageid': 42}]}]
        with patch('registrations.otp_providers.urlopen', return_value=FakeResponse(payload)) as send:
            KavenegarProvider().send(mobile='09120000000', code='123456', challenge_id=1, expires_in=120)
        request, = send.call_args.args
        self.assertIn('/sms/send.json', request.full_url)
        body = request.data.decode()
        self.assertIn('receptor=09120000000', body)
        self.assertIn('sender=10004346', body)
        self.assertIn('123456', parse_qs(body)['message'][0])

    def test_api_failure_is_not_reported_as_success(self):
        payload = [{'return': {'status': 500, 'message': 'failed'}, 'entries': []}]
        with patch('registrations.otp_providers.urlopen', return_value=FakeResponse(payload)):
            with self.assertRaises(OTPUnavailable):
                KavenegarProvider().send(mobile='09120000000', code='123456', challenge_id=1, expires_in=120)

    def test_top_level_return_object_is_also_supported(self):
        payload = {'return': {'status': 200, 'message': 'خاطر جمع'}, 'entries': [{'status': 5}]}
        with patch('registrations.otp_providers.urlopen', return_value=FakeResponse(payload)):
            KavenegarProvider().send(mobile='09120000000', code='123456', challenge_id=1, expires_in=120)

    def test_notification_message_uses_same_sms_endpoint(self):
        payload = [{'return': {'status': 200, 'message': 'خاطر جمع'}, 'entries': [{'status': 5}]}]
        with patch('registrations.otp_providers.urlopen', return_value=FakeResponse(payload)) as send:
            KavenegarProvider().send_message(mobile='09120000000', text='کانون معرفت\nکد پیگیری: 1234567890', event_id='registration-message-1')
        self.assertIn('کانون معرفت', parse_qs(send.call_args.args[0].data.decode())['message'][0])

    def test_timeout_is_converted_to_safe_provider_error(self):
        with patch('registrations.otp_providers.urlopen', side_effect=TimeoutError):
            with self.assertRaises(OTPUnavailable):
                KavenegarProvider().send(mobile='09120000000', code='123456', challenge_id=1, expires_in=120)
