from django.urls import reverse
from django.test import override_settings

from core.testing import MediaAPITestCase, image_upload
from programs.models import Program
from registrations.models import Registration
from registrations.tests.access import access_headers
from payments.models import Payment, PaymentConfiguration


class PaymentTests(MediaAPITestCase):
    def setUp(self):
        super().setUp()
        self.program = Program.objects.create(title='Paid Camp', description='Text', kind='camp', status='published',
                                              registration_open=True, login_required=False, price=350000)
        self.registration = Registration.objects.create(program=self.program, full_name='Guest', phone='09123456789',
                                                        amount=350000, status='awaiting_payment')
        PaymentConfiguration.objects.create(card_enabled=True, card_number='6037991234567890', card_holder='Kanoon')
        self.header = access_headers(self.registration)

    def submit(self):
        return self.client.post(reverse('payment-card-receipts'), {
            'registration': str(self.registration.pk), 'receipt': image_upload('receipt.png'),
            'reference': '123456', 'amount': 1, 'status': 'approved',
        }, format='multipart', **self.header)

    def test_card_receipt_review_confirms_registration(self):
        response = self.submit()
        self.assertEqual(response.status_code, 201, response.data)
        payment = Payment.objects.get()
        self.assertEqual(payment.amount, self.registration.amount)
        self.assertEqual(payment.status, 'pending')
        self.registration.refresh_from_db()
        self.assertEqual(self.registration.status, 'awaiting_payment')
        self.assertEqual(self.submit().status_code, 400)
        review_url = reverse('payment-review', args=[payment.pk])
        self.assertEqual(self.client.post(review_url, {'approve': True}, **self.header).status_code, 401)
        self.as_user()
        self.assertEqual(self.client.post(review_url, {'approve': True}).status_code, 403)
        self.as_staff()
        response = self.client.post(review_url, {'approve': True, 'note': 'Receipt checked'})
        self.assertEqual(response.status_code, 200, response.data)
        payment.refresh_from_db()
        self.registration.refresh_from_db()
        self.assertEqual(self.registration.status, 'confirmed')
        self.assertEqual(payment.reviewed_by, self.staff)
        self.assertIsNotNone(payment.reviewed_at)
        self.assertEqual(self.client.post(review_url, {'approve': False}).status_code, 400)
        self.assertEqual(self.client.post(reverse('registration-cancel', args=[self.registration.pk])).status_code, 400)

    def test_rejection_allows_resubmitting_and_private_receipt(self):
        response = self.submit()
        payment_id = response.data['id']
        receipt_url = reverse('payment-receipt', args=[payment_id])
        self.assertEqual(self.client.get(receipt_url).status_code, 401)
        self.as_user()
        self.assertEqual(self.client.get(receipt_url).status_code, 403)
        self.as_guest()
        receipt = self.client.get(receipt_url, **self.header)
        self.assertEqual(receipt.status_code, 200)
        self.assertTrue(b''.join(receipt.streaming_content).startswith(b'\x89PNG'))
        self.as_staff()
        response = self.client.post(reverse('payment-review', args=[payment_id]), {'approve': False, 'note': 'Unreadable'})
        self.assertEqual(response.status_code, 200)
        self.registration.refresh_from_db()
        self.assertEqual(self.registration.status, 'awaiting_payment')
        self.as_guest()
        self.assertEqual(self.submit().status_code, 201)

    def test_configuration_is_public_but_only_staff_can_edit(self):
        response = self.client.get(reverse('payment-settings'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['currency'], 'IRT')
        self.assertFalse(response.data['online_enabled'])
        self.assertEqual(self.client.put(reverse('payment-settings'), {'card_enabled': False}).status_code, 401)
        self.as_staff()
        self.assertEqual(self.client.put(reverse('payment-settings'), {'card_enabled': True, 'card_number': '', 'card_holder': ''}).status_code, 400)
        response = self.client.put(reverse('payment-settings'), {'card_enabled': False, 'card_number': '6037991234567890', 'card_holder': 'Kanoon'})
        self.assertEqual(response.status_code, 200)
        self.as_guest()
        self.assertEqual(self.client.get(reverse('payment-settings')).data['card_number'], '')
        self.assertEqual(self.submit().status_code, 400)

    def test_receipt_submission_requires_registration_access(self):
        self.header = {}
        self.assertEqual(self.submit().status_code, 401)
        self.assertFalse(Payment.objects.exists())

    def test_free_or_cancelled_registration_cannot_be_paid(self):
        self.registration.amount, self.registration.status = 0, 'confirmed'
        self.registration.save()
        self.assertEqual(self.submit().status_code, 400)
        self.registration.amount, self.registration.status = 350000, 'cancelled'
        self.registration.save()
        self.assertEqual(self.submit().status_code, 400)

    @override_settings(PAYMENT_GATEWAY_BACKEND='', PAYMENT_CALLBACK_URL='')
    def test_unconfigured_gateway_returns_unavailable_without_payment(self):
        response = self.client.post(reverse('payment-online-start'), {'registration': str(self.registration.pk)}, **self.header)
        self.assertEqual(response.status_code, 503)
        self.assertFalse(Payment.objects.exists())

    @override_settings(PAYMENT_GATEWAY_BACKEND='payments.tests.fake_gateway.FakeGateway', PAYMENT_CALLBACK_URL='https://frontend.example/return')
    def test_online_adapter_verification_is_idempotent_and_uses_server_amount(self):
        response = self.client.post(reverse('payment-online-start'), {'registration': str(self.registration.pk), 'amount': 1}, **self.header)
        self.assertEqual(response.status_code, 201, response.data)
        payment = Payment.objects.get()
        self.assertEqual(payment.amount, 350000)
        self.as_staff()
        self.assertEqual(self.client.post(reverse('payment-review', args=[payment.pk]), {'approve': True}).status_code, 400)
        self.as_guest()
        verify_url = reverse('payment-online-verify', args=[payment.pk])
        for _ in range(2):
            self.assertEqual(self.client.post(verify_url, {'success': True, 'amount': 1}, **self.header).status_code, 200)
        self.registration.refresh_from_db()
        self.assertEqual(self.registration.status, 'confirmed')

    @override_settings(PAYMENT_GATEWAY_BACKEND='payments.tests.fake_gateway.WrongAmountGateway', PAYMENT_CALLBACK_URL='https://frontend.example/return')
    def test_gateway_mismatched_amount_never_confirms_registration(self):
        response = self.client.post(reverse('payment-online-start'), {'registration': str(self.registration.pk)}, **self.header)
        self.assertEqual(response.status_code, 201)
        response = self.client.post(reverse('payment-online-verify', args=[response.data['payment']]), {}, **self.header)
        self.assertEqual(response.status_code, 400)
        self.registration.refresh_from_db()
        self.assertEqual(self.registration.status, 'awaiting_payment')
