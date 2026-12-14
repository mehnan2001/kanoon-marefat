from types import SimpleNamespace

from django.test import SimpleTestCase, override_settings

from registrations.notifications import TEXTS, notification_text, public_tracking_url


class NotificationTextTests(SimpleTestCase):
    def setUp(self):
        self.registration = SimpleNamespace(
            tracking_code='0123456789',
            amount=100,
            payment_deadline=None,
            initial_approved_at=None,
            program=SimpleNamespace(title='اردوی نمونه'),
        )

    def test_all_current_templates_have_single_identity_prefix_values(self):
        for kind in TEXTS:
            if kind == 'initial_expired':
                continue
            text = notification_text(self.registration, kind)
            self.assertEqual(text.count('مسجدالمهدی'), 1, kind)
            self.assertEqual(text.count('اردوی نمونه'), 1, kind)
            self.assertEqual(text.count('0123456789'), 1, kind)

    @override_settings(PUBLIC_BASE_URL='https://example.test/')
    def test_sms_templates_never_include_tracking_url(self):
        text = notification_text(self.registration, 'initial_approved')
        self.assertNotIn('http://', text)
        self.assertNotIn('https://', text)
        self.assertEqual(public_tracking_url(), 'https://example.test/track/')

    @override_settings(PUBLIC_BASE_URL='http://localhost:8000/')
    def test_invalid_public_base_does_not_create_local_or_insecure_link(self):
        self.assertEqual(public_tracking_url(), '')
        self.assertNotIn('پیگیری و ادامه:', notification_text(self.registration, 'initial_approved'))
