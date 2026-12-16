from datetime import timedelta

from django.urls import reverse
from django.utils import timezone

from core.testing import MediaAPITestCase
from programs.form_schema import form_revision
from programs.models import FormField, Program
from registrations.models import Registration
from registrations.models import RegistrationNotification
from registrations.expiration import expiration_reason
from payments.models import Payment


class AdminRegistrationFormRevisionTests(MediaAPITestCase):
    def setUp(self):
        super().setUp()
        self.program = Program.objects.create(
            title='ثبت‌نام مدیر', description='Test', status=Program.Status.PUBLISHED,
            registration_open=True, login_required=False, price=100,
        )
        FormField.objects.create(
            program=self.program, key='mobile', label='موبایل', kind=FormField.Kind.PHONE,
            system_role='registrant_mobile',
        )
        FormField.objects.create(
            program=self.program, key='rules', label='قوانین', kind=FormField.Kind.RULES,
            content='قوانین نسخه اول', required=False,
        )
        FormField.objects.create(
            program=self.program, key='accept', label='پذیرش قوانین', kind=FormField.Kind.ACCEPTANCE,
            required=True, rules_key='rules',
        )
        self.url = reverse('registration-admin-create')

    def payload(self, **extra):
        return {
            'program': self.program.pk,
            'answers': '{"mobile":"09123456789","accept":false}',
            'manager_state': 'awaiting_payment',
            **extra,
        }

    def test_manager_registration_uses_current_revision_and_does_not_require_acceptance(self):
        self.as_staff()
        response = self.client.post(self.url, self.payload(), format='multipart')
        self.assertEqual(response.status_code, 201, response.data)
        row = Registration.objects.get(pk=response.data['id'])
        self.assertEqual(row.status, Registration.Status.AWAITING_PAYMENT)
        self.assertEqual(row.answers['accept'], False)

    def test_explicit_stale_revision_is_rejected_without_creating_registration(self):
        self.as_staff()
        stale = form_revision(list(self.program.fields.all()), legacy_identity_fields=self.program.legacy_identity_fields)
        FormField.objects.filter(program=self.program, key='rules').update(content='قوانین نسخه دوم')
        response = self.client.post(self.url, self.payload(form_revision=stale), format='multipart')
        self.assertEqual(response.status_code, 400)
        self.assertIn('form_revision', response.data)
        self.assertFalse(Registration.objects.filter(program=self.program).exists())


class ActiveManualPaymentTests(MediaAPITestCase):
    def setUp(self):
        super().setUp()
        self.program = Program.objects.create(
            title='پرداخت فعال', description='Test', status=Program.Status.PUBLISHED,
            registration_open=True, login_required=False, price=100,
        )
        self.registration = Registration.objects.create(
            program=self.program, full_name='Participant', phone='09123456789', amount=100,
            status=Registration.Status.AWAITING_PAYMENT, review_state='awaiting_receipt',
            payment_deadline=timezone.now() + timedelta(hours=4),
        )
        self.url = reverse('registration-manual-payment', args=[self.registration.pk])

    def test_active_registration_can_be_finalized_with_manual_payment_and_outbox(self):
        self.as_staff()
        response = self.client.post(self.url, {
            'amount': '100', 'method': 'card', 'reference': 'BANK-1', 'note': 'دریافت نقدی',
        })
        self.assertEqual(response.status_code, 200, response.data)
        self.registration.refresh_from_db()
        self.assertEqual(self.registration.status, Registration.Status.CONFIRMED)
        self.assertEqual(self.registration.review_state, 'approved')
        payment = self.registration.payments.get()
        self.assertEqual(payment.status, Payment.Status.APPROVED)
        self.assertEqual(payment.gateway, 'manual_admin')
        self.assertEqual(payment.reviewed_by, self.staff)
        self.assertTrue(RegistrationNotification.objects.filter(registration=self.registration, kind='approved').exists())
        self.assertNotEqual(expiration_reason(self.registration), 'eligible')

    def test_unpaid_bale_invoice_does_not_block_but_successful_bale_does(self):
        Payment.objects.create(registration=self.registration, method=Payment.Method.BALE,
                                amount=100, bale_payload='invoice-only')
        self.as_staff()
        response = self.client.post(self.url, {'amount': '100', 'method': 'card'})
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(self.registration.payments.filter(status=Payment.Status.APPROVED).count(), 1)

        second = Registration.objects.create(
            program=self.program, full_name='Second', phone='09123456788', amount=100,
            status=Registration.Status.AWAITING_PAYMENT, review_state='awaiting_receipt',
            payment_deadline=timezone.now() + timedelta(hours=4),
        )
        Payment.objects.create(registration=second, method=Payment.Method.BALE, amount=100,
                               bale_payload='invoice-two', external_transaction_id='tx-1')
        response = self.client.post(reverse('registration-manual-payment', args=[second.pk]),
                                    {'amount': '100', 'method': 'card'})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(second.payments.filter(status=Payment.Status.APPROVED).count(), 0)
