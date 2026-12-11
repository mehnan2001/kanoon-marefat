from unittest.mock import patch

from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from datetime import timedelta

from core.testing import MediaAPITestCase, image_upload
from programs.models import Program
from registrations.models import Registration
from registrations.tests.access import access_headers
from payments.models import Payment, PaymentConfiguration


class BalePaymentTests(MediaAPITestCase):
    webhook_url = lambda self, secret='secret': reverse('payment-bale-webhook', kwargs={'webhook_secret': secret})
    def setUp(self):
        super().setUp()
        program = Program.objects.create(title='Bale Camp', description='Text', kind='camp', status='published', registration_open=True, price=350000)
        self.registration = Registration.objects.create(program=program, full_name='Guest', phone='09123456789', amount=350000, status='awaiting_payment', review_state='awaiting_receipt')
        PaymentConfiguration.objects.create(bale_enabled=True, bale_username='masjed_bot')
        self.headers = access_headers(self.registration)

    @override_settings(BALE_BOT_TOKEN='bot-token', BALE_WALLET_TOKEN='real-token-not-used', BALE_WEBHOOK_SECRET='secret')
    def test_start_uses_database_amount_and_secure_expiring_payload(self):
        response = self.client.post(reverse('payment-bale-start'), {'registration': str(self.registration.pk), 'amount': 1}, **self.headers)
        self.assertEqual(response.status_code, 201, response.data)
        payment = Payment.objects.get()
        self.assertEqual(payment.amount, self.registration.amount)
        self.assertTrue(payment.bale_payload)
        self.assertIn('masjed_bot', response.data['redirect_url'])

    @override_settings(BALE_BOT_TOKEN='bot-token', BALE_WALLET_TOKEN='real-token-not-used', BALE_WEBHOOK_SECRET='secret')
    @patch('payments.bale.api_call')
    def test_bale_messages_are_plain_text_with_real_newlines(self, api_call):
        from payments.bale import bale_message, send_message
        values = {'full_name': 'علی رضایی', 'program': 'اردوی طبیعت', 'amount': 100000, 'code': '0123456789'}
        kinds = ['welcome', 'invalid', 'already_paid', 'not_payable', 'invoice_sent', 'waiting', 'financial_review', 'success']
        for kind in kinds:
            text = bale_message(kind, **values)
            self.assertNotIn('<b>', text)
            self.assertNotIn('</b>', text)
            self.assertNotIn(r'\n', text)
            self.assertTrue(text.endswith('🕌 مسجدالمهدی (عج)'))
        success = bale_message('success', **values)
        self.assertIn('۱۰۰٬۰۰۰ تومان', success)
        self.assertIn('۰۱۲۳۴۵۶۷۸۹', success)
        send_message(42, success)
        payload = api_call.call_args.args[1]
        self.assertEqual(payload['text'], success)
        self.assertNotIn('parse_mode', payload)

    @override_settings(BALE_BOT_TOKEN='bot-token', BALE_WALLET_TOKEN='real-token-not-used', BALE_WEBHOOK_SECRET='secret')
    @patch('payments.bale.api_call')
    def test_start_sends_invoice_and_success_requires_inquiry(self, api_call):
        from payments.bale import handle_update, create_request
        payment, _ = create_request(self.registration.pk)
        api_call.side_effect = [{'message_id': 77}, {'id': 'tx-1', 'status': 'paid', 'amount': 3500000}]
        update = {'message': {'chat': {'id': 42}, 'text': '/start ' + payment.bale_payload, 'from': {'id': 42}}}
        handle_update(update)
        self.assertEqual(api_call.call_args_list[0].args[0], 'sendInvoice')
        invoice_payload = api_call.call_args_list[0].args[1]
        self.assertEqual(invoice_payload['title'], '🧾 صورتحساب ثبت‌نام')
        self.assertIn('📌 برنامه: Bale Camp', invoice_payload['description'])
        self.assertIn('💳 مبلغ قابل پرداخت: ۳۵۰٬۰۰۰ تومان', invoice_payload['description'])
        self.assertIn('🕌 مسجدالمهدی (عج)', invoice_payload['description'])
        self.assertNotIn(r'\n', invoice_payload['description'])
        self.assertNotIn('Bale Camp', invoice_payload['title'])
        self.assertEqual(invoice_payload['prices'][0]['label'], 'هزینه ثبت‌نام')
        self.assertEqual(invoice_payload['prices'][0]['amount'], 3500000)
        self.assertEqual(invoice_payload['currency'], 'IRR')
        self.assertEqual(len([call for call in api_call.call_args_list if call.args[0] == 'sendInvoice']), 1)
        self.assertEqual(len([call for call in api_call.call_args_list if call.args[0] == 'sendMessage']), 0)
        payment.refresh_from_db(); self.assertEqual(payment.bale_invoice_id, '77')
        successful = {'currency': 'IRR', 'total_amount': 3500000, 'invoice_payload': payment.bale_payload,
                      'telegram_payment_charge_id': 'tx-1', 'provider_payment_charge_id': 'ref-1'}
        handle_update({'message': {'successful_payment': successful, 'from': {'id': 42}}})
        payment.refresh_from_db(); self.registration.refresh_from_db()
        self.assertEqual(payment.status, Payment.Status.APPROVED)
        self.assertEqual(self.registration.status, Registration.Status.CONFIRMED)

    @override_settings(BALE_BOT_TOKEN='bot-token', BALE_WALLET_TOKEN='real-token-not-used', BALE_WEBHOOK_SECRET='secret')
    @patch('payments.bale.api_call')
    def test_invoice_and_success_do_not_expose_personal_name_to_guest_chat(self, api_call):
        from payments.bale import bale_confirmation_text, create_request, handle_update
        payment, _ = create_request(self.registration.pk)
        api_call.return_value = {'message_id': 77}
        handle_update({'message': {'chat': {'id': 42}, 'text': '/start ' + payment.bale_payload}})
        invoice = next(call.args[1] for call in api_call.call_args_list if call.args[0] == 'sendInvoice')
        self.assertNotIn(self.registration.full_name, invoice['description'])
        self.assertIn(self.registration.tracking_code.translate(str.maketrans('0123456789', '۰۱۲۳۴۵۶۷۸۹')), invoice['description'])
        self.assertNotIn(self.registration.full_name, bale_confirmation_text(payment))

    @override_settings(BALE_BOT_TOKEN='bot-token', BALE_WALLET_TOKEN='real-token-not-used', BALE_WEBHOOK_SECRET='secret')
    @patch('payments.bale.api_call')
    def test_start_message_counts_are_not_redundant(self, api_call):
        from payments.bale import create_request, handle_update
        handle_update({'message': {'chat': {'id': 42}, 'text': '/start'}})
        self.assertEqual([call.args[0] for call in api_call.call_args_list], ['sendMessage'])
        api_call.reset_mock()
        handle_update({'message': {'chat': {'id': 42}, 'text': '/start invalid-payload'}})
        self.assertEqual([call.args[0] for call in api_call.call_args_list], ['sendMessage'])
        api_call.reset_mock()
        payment, _ = create_request(self.registration.pk)
        api_call.return_value = {'message_id': 77}
        handle_update({'message': {'chat': {'id': 42}, 'text': '/start ' + payment.bale_payload}})
        self.assertEqual([call.args[0] for call in api_call.call_args_list], ['sendInvoice'])

    @override_settings(BALE_BOT_TOKEN='bot-token', BALE_WALLET_TOKEN='real-token-not-used', BALE_WEBHOOK_SECRET='secret')
    @patch('payments.bale.api_call')
    def test_webhook_rejects_without_secret_and_mismatch(self, api_call):
        payment, _ = __import__('payments.bale', fromlist=['create_request']).create_request(self.registration.pk)
        update = {'message': {'successful_payment': {'invoice_payload': payment.bale_payload}}}
        self.assertEqual(self.client.post('/api/v1/payments/bale-webhook/', update, format='json').status_code, 405)
        self.assertEqual(self.client.post(self.webhook_url('bad'), update, format='json').status_code, 403)
        api_call.assert_not_called()

    @override_settings(BALE_BOT_TOKEN='bot-token', BALE_WALLET_TOKEN='real-token-not-used', BALE_WEBHOOK_SECRET='secret')
    @patch('payments.bale.api_call')
    def test_successful_payment_failure_stays_pending_for_retry(self, api_call):
        payment, _ = __import__('payments.bale', fromlist=['create_request']).create_request(self.registration.pk)
        update = {'message': {'successful_payment': {'currency': 'IRR', 'total_amount': 3500000, 'invoice_payload': payment.bale_payload, 'telegram_payment_charge_id': 'tx-1', 'provider_payment_charge_id': 'ref-1'}, 'from': {'id': 42}}}
        api_call.side_effect = [RuntimeError('timeout')]
        response = self.client.post(self.webhook_url(), update, format='json')
        payment.refresh_from_db(); self.registration.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(payment.status, Payment.Status.PENDING)
        self.assertEqual(payment.error_code, 'inquiry_failed_or_mismatch')
        self.assertEqual(payment.external_transaction_id, 'tx-1')
        self.assertEqual(Payment.objects.count(), 1)

    @override_settings(BALE_BOT_TOKEN='bot-token', BALE_WALLET_TOKEN='real-token-not-used', BALE_WEBHOOK_SECRET='secret')
    def test_repeated_start_reuses_active_request_and_expiry_allows_new_request(self):
        from payments.bale import create_request
        first, _ = create_request(self.registration.pk)
        second, _ = create_request(self.registration.pk)
        self.assertEqual(first.pk, second.pk)
        first.expires_at = timezone.now() - timedelta(minutes=1)
        first.save(update_fields=['expires_at'])
        third, _ = create_request(self.registration.pk)
        self.assertNotEqual(first.pk, third.pk)
        first.refresh_from_db()
        self.assertEqual(first.status, Payment.Status.REJECTED)

    def test_card_receipt_supersedes_unfinished_bale_attempt(self):
        from payments.bale import create_request
        config = PaymentConfiguration.objects.get(pk=1)
        config.card_enabled = True; config.card_number = '6037991234567890'; config.card_holder = 'Kanoon'; config.save()
        create_request(self.registration.pk)
        response = self.client.post(reverse('payment-card-receipts'), {'registration': str(self.registration.pk), 'receipt': image_upload('card.png')}, format='multipart', **self.headers)
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(Payment.objects.filter(method=Payment.Method.BALE, status=Payment.Status.PENDING).count(), 0)
        self.assertEqual(Payment.objects.filter(method=Payment.Method.CARD, status=Payment.Status.PENDING).count(), 1)

    @override_settings(BALE_BOT_TOKEN='bot-token', BALE_WALLET_TOKEN='real-token-not-used', BALE_WEBHOOK_SECRET='secret', PUBLIC_BASE_URL='https://site.example')
    @patch('registrations.notifications.queue_notification')
    @patch('payments.bale.api_call')
    def test_verified_payment_sends_bale_message_and_queues_sms_after_commit(self, api_call, queue_notification):
        from payments.bale import create_request, handle_update
        config = PaymentConfiguration.objects.get(pk=1); config.bale_test_mode = False; config.save(update_fields=['bale_test_mode'])
        payment, _ = create_request(self.registration.pk)
        api_call.side_effect = [{'id': 'tx-notify', 'status': 'paid', 'amount': 3500000}, {'ok': True}]
        successful = {'currency': 'IRR', 'total_amount': 3500000, 'invoice_payload': payment.bale_payload,
                      'telegram_payment_charge_id': 'tx-notify', 'provider_payment_charge_id': 'ref-notify'}
        with self.captureOnCommitCallbacks(execute=True):
            handle_update({'message': {'chat': {'id': 42}, 'successful_payment': successful, 'from': {'id': 42}}})
        payment.refresh_from_db()
        self.assertEqual(payment.bale_notification_status, 'sent')
        queue_notification.assert_called_once()
        message_call = api_call.call_args_list[-1]
        self.assertEqual(message_call.args[0], 'sendMessage')
        self.assertIn(self.registration.tracking_code.translate(str.maketrans('0123456789', '۰۱۲۳۴۵۶۷۸۹')), message_call.args[1]['text'])
        self.assertIn('reply_markup', message_call.args[1])

    @override_settings(BALE_BOT_TOKEN='bot-token', BALE_WALLET_TOKEN='real-token-not-used', BALE_WEBHOOK_SECRET='secret')
    @patch('payments.bale.api_call', side_effect=[RuntimeError('provider down'), {'ok': True}])
    def test_bale_notification_failure_is_retryable_and_not_duplicated(self, api_call):
        from payments.bale import send_bale_confirmation
        payment = Payment.objects.create(registration=self.registration, amount=self.registration.amount,
            method=Payment.Method.BALE, status=Payment.Status.APPROVED,
            provider_data={'chat_id': 42}, bale_notification_status='pending')
        self.assertFalse(send_bale_confirmation(payment.pk))
        payment.refresh_from_db(); self.assertEqual(payment.bale_notification_status, 'failed')
        self.assertTrue(send_bale_confirmation(payment.pk, retry=True))
        self.assertEqual(api_call.call_count, 2)

    @override_settings(BALE_BOT_TOKEN='bot-token', BALE_WALLET_TOKEN='real-token-not-used', BALE_WEBHOOK_SECRET='secret')
    @patch('payments.bale.api_call', return_value={'ok': True})
    def test_test_mode_marks_sms_skipped_and_bale_message_is_explicitly_test(self, api_call):
        from payments.bale import send_bale_confirmation
        payment = Payment.objects.create(registration=self.registration, amount=self.registration.amount,
            method=Payment.Method.BALE, status=Payment.Status.APPROVED,
            provider_data={'chat_id': 42}, bale_notification_status='pending', sms_notification_status='skipped_test_mode')
        self.assertTrue(send_bale_confirmation(payment.pk))
        self.assertIn('آزمایشی', api_call.call_args.args[1]['text'])

    @override_settings(BALE_BOT_TOKEN='bot-token', BALE_WALLET_TOKEN='real-token-not-used', BALE_WEBHOOK_SECRET='secret')
    @patch('registrations.notifications.queue_notification')
    @patch('payments.bale.api_call')
    def test_manager_inquiry_uses_same_post_commit_notifications(self, api_call, queue_notification):
        from payments.bale import inquire_payment
        config = PaymentConfiguration.objects.get(pk=1); config.bale_test_mode = False; config.save(update_fields=['bale_test_mode'])
        successful = {'currency': 'IRR', 'total_amount': 3500000, 'invoice_payload': 'payload',
                      'telegram_payment_charge_id': 'tx-manager', 'provider_payment_charge_id': 'ref-manager'}
        payment = Payment.objects.create(registration=self.registration, amount=350000, method=Payment.Method.BALE,
            status=Payment.Status.PENDING, external_transaction_id='tx-manager',
            provider_data={'successful_payment': successful, 'chat_id': 42}, bale_payload='payload')
        api_call.side_effect = [{'id': 'tx-manager', 'status': 'paid', 'amount': 3500000}, {'ok': True}]
        with self.captureOnCommitCallbacks(execute=True):
            inquire_payment(payment.pk)
        payment.refresh_from_db()
        self.assertEqual(payment.status, Payment.Status.APPROVED)
        self.assertEqual(payment.bale_notification_status, 'sent')
        queue_notification.assert_called_once()

    @override_settings(BALE_BOT_TOKEN='bot-token', BALE_WALLET_TOKEN='real-token-not-used', BALE_TEST_WALLET_TOKEN='test-token', BALE_WEBHOOK_SECRET='secret')
    @patch('payments.bale.api_call')
    def test_test_mode_selects_official_test_token(self, api_call):
        from payments.bale import create_request, handle_update
        payment, _ = create_request(self.registration.pk)
        handle_update({'message': {'chat': {'id': 42}, 'text': '/start ' + payment.bale_payload}})
        invoice = next(call for call in api_call.call_args_list if call.args[0] == 'sendInvoice')
        self.assertEqual(invoice.args[1]['provider_token'], 'test-token')

    @override_settings(BALE_BOT_TOKEN='bot-token', BALE_TEST_WALLET_TOKEN='test-token', BALE_WEBHOOK_SECRET='secret')
    @patch('payments.bale.api_call', return_value={'message_id': 91})
    def test_public_tracking_issues_guest_bale_grant_without_otp(self, api_call):
        from payments.bale import create_request
        self.registration.review_state = 'approved'
        self.registration.status = 'awaiting_payment'
        self.registration.save(update_fields=['review_state', 'status'])
        status_response = self.client.post(reverse('registration-public-status'), {'tracking_code': self.registration.tracking_code})
        self.assertEqual(status_response.status_code, 200)
        grant = status_response.data['bale_guest_grant']
        self.assertTrue(grant)
        response = self.client.post(reverse('payment-bale-start'), {'guest_grant': grant})
        self.assertEqual(response.status_code, 201, response.data)
        self.assertIn('masjed_bot', response.data['redirect_url'])

    @override_settings(BALE_BOT_TOKEN='bot-token', BALE_TEST_WALLET_TOKEN='test-token', BALE_WEBHOOK_SECRET='secret')
    def test_guest_bale_start_rejects_invalid_grant(self):
        self.registration.review_state = 'approved'
        self.registration.status = 'awaiting_payment'
        self.registration.save(update_fields=['review_state', 'status'])
        response = self.client.post(reverse('payment-bale-start'), {'registration': str(self.registration.pk), 'guest_grant': 'invalid'})
        self.assertEqual(response.status_code, 403)
