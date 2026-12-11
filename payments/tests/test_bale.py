from unittest.mock import patch

from django.test import override_settings
from django.urls import reverse

from core.testing import MediaAPITestCase
from programs.models import Program
from registrations.models import Registration
from registrations.tests.access import access_headers
from payments.models import Payment, PaymentConfiguration


class BalePaymentTests(MediaAPITestCase):
    def setUp(self):
        super().setUp()
        program = Program.objects.create(title='Bale Camp', description='Text', kind='camp', status='published', registration_open=True, price=350000)
        self.registration = Registration.objects.create(program=program, full_name='Guest', phone='09123456789', amount=350000, status='awaiting_payment', review_state='awaiting_receipt')
        PaymentConfiguration.objects.create(bale_enabled=True, bale_username='masjed_bot')
        self.headers = access_headers(self.registration)

    @override_settings(BALE_BOT_TOKEN='bot-token', BALE_WALLET_TOKEN='WALLET-TEST-1111111111111111')
    def test_start_uses_database_amount_and_secure_expiring_payload(self):
        response = self.client.post(reverse('payment-bale-start'), {'registration': str(self.registration.pk), 'amount': 1}, **self.headers)
        self.assertEqual(response.status_code, 201, response.data)
        payment = Payment.objects.get()
        self.assertEqual(payment.amount, self.registration.amount)
        self.assertTrue(payment.bale_payload)
        self.assertIn('masjed_bot', response.data['redirect_url'])

    @override_settings(BALE_BOT_TOKEN='bot-token', BALE_WALLET_TOKEN='WALLET-TEST-1111111111111111')
    @patch('payments.bale.api_call')
    def test_successful_payment_is_idempotent_and_matches_rial_amount(self, api_call):
        payment, _ = __import__('payments.bale', fromlist=['create_request']).create_request(self.registration.pk)
        update = {'message': {'successful_payment': {'currency': 'IRR', 'total_amount': 3500000, 'invoice_payload': payment.bale_payload, 'telegram_payment_charge_id': 'tx-1', 'provider_payment_charge_id': 'ref-1'}, 'from': {'id': 42}}}
        self.client.post(reverse('payment-bale-webhook'), update, format='json')
        self.client.post(reverse('payment-bale-webhook'), update, format='json')
        payment.refresh_from_db(); self.registration.refresh_from_db()
        self.assertEqual(payment.status, Payment.Status.APPROVED)
        self.assertEqual(self.registration.status, Registration.Status.CONFIRMED)
        self.assertEqual(Payment.objects.count(), 1)
