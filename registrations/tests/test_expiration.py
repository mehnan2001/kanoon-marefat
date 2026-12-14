from datetime import timedelta
import io
from unittest.mock import patch

from django.core import management
from django.test import TestCase, TransactionTestCase
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from programs.models import Program
from registrations.expiration import expire_registration, expiration_reason, remind_payment
from registrations.models import Registration, RegistrationNotification
from payments.services import ensure_payable
from payments.models import Payment
from core.testing import image_upload


class TwoStepExpirationTests(TestCase):
    def setUp(self):
        self.program = Program.objects.create(
            title='Two step', description='test', status='published',
            registration_open=True, price=100, capacity=2,
            requires_initial_approval=True,
        )
        self.now = timezone.now()

    def registration(self, state, **extra):
        return Registration.objects.create(
            program=self.program, full_name='Person', phone='09123456789',
            amount=100, status=Registration.Status.AWAITING_PAYMENT,
            review_state=state, **extra,
        )

    def test_initial_approval_never_expires(self):
        row = self.registration('awaiting_initial_approval',
                                initial_approval_deadline=self.now - timedelta(seconds=1))
        self.assertFalse(expire_registration(row.pk, now=self.now))
        row.refresh_from_db()
        self.assertEqual(row.status, Registration.Status.AWAITING_PAYMENT)
        self.assertEqual(row.review_state, 'awaiting_initial_approval')
        self.assertEqual(self.program.registrations.exclude(status='cancelled').count(), 1)
        self.assertFalse(RegistrationNotification.objects.filter(registration=row).exists())

    def test_payment_expiry_cancels_only_without_a_submitted_receipt(self):
        row = self.registration('awaiting_receipt',
                                initial_approved_at=self.now - timedelta(hours=25),
                                payment_deadline=self.now - timedelta(seconds=1))
        self.assertTrue(expire_registration(row.pk, now=self.now))
        row.refresh_from_db()
        self.assertEqual(row.review_state, 'expired_payment')
        notice=RegistrationNotification.objects.get(registration=row)
        self.assertEqual(notice.kind, 'payment_expired')
        self.assertIn(row.tracking_code, notice.text)

    @patch('registrations.expiration.timezone.now')
    def test_command_dry_run_does_not_change_registration_payment_or_outbox(self, mocked_now):
        mocked_now.return_value = self.now
        row = self.registration('', payment_deadline=self.now - timedelta(seconds=1))
        before_registration = dict(Registration.objects.values().get(pk=row.pk))
        before_notifications = list(RegistrationNotification.objects.values_list('pk', 'status'))
        before_payments = list(Payment.objects.values_list('pk', 'status'))
        output = io.StringIO()
        management.call_command('expire_pending_registrations', '--dry-run', verbosity=0, stdout=output)
        row.refresh_from_db()
        self.assertEqual(expiration_reason(row, now=self.now), 'eligible')
        self.assertEqual(dict(Registration.objects.values().get(pk=row.pk)), before_registration)
        self.assertEqual(list(RegistrationNotification.objects.values_list('pk', 'status')), before_notifications)
        self.assertEqual(list(Payment.objects.values_list('pk', 'status')), before_payments)
        self.assertIn('dry-run', output.getvalue())

    def test_pending_receipt_is_not_expired(self):
        row = self.registration('awaiting_review',
                                payment_deadline=self.now - timedelta(seconds=1))
        Payment.objects.create(registration=row, amount=100, status=Payment.Status.PENDING, receipt=image_upload())
        self.assertFalse(expire_registration(row.pk, now=self.now))
        row.refresh_from_db()
        self.assertEqual(row.status, Registration.Status.AWAITING_PAYMENT)

    def test_approved_payment_is_never_expired_even_if_registration_is_historically_inconsistent(self):
        row = self.registration('', payment_deadline=self.now - timedelta(seconds=1))
        Payment.objects.create(registration=row, amount=100, status=Payment.Status.APPROVED,
                               method=Payment.Method.BALE)
        self.assertFalse(expire_registration(row.pk, now=self.now))
        row.refresh_from_db()
        self.assertEqual(row.status, Registration.Status.AWAITING_PAYMENT)
        self.assertEqual(expiration_reason(row, now=self.now), 'approved_payment_present')

    def test_payment_is_blocked_before_initial_approval(self):
        row = self.registration('awaiting_initial_approval')
        with self.assertRaises(ValidationError):
            ensure_payable(row)

    def test_legacy_paid_registration_keeps_existing_payment_policy(self):
        self.program.requires_initial_approval = False
        self.program.save(update_fields=['requires_initial_approval'])
        row = self.registration('')
        ensure_payable(row)

    def test_non_approval_registration_gets_payment_deadline_and_expires(self):
        self.program.requires_initial_approval = False
        self.program.save(update_fields=['requires_initial_approval'])
        deadline = self.now - timedelta(seconds=1)
        row = self.registration('', payment_deadline=deadline)
        self.assertTrue(expire_registration(row.pk, now=self.now))
        row.refresh_from_db()
        self.assertEqual(row.review_state, 'expired_payment')
        self.assertEqual(row.status, Registration.Status.CANCELLED)

    def test_payment_reminder_is_idempotent_and_skips_submitted_receipt(self):
        self.program.requires_initial_approval = False
        self.program.save(update_fields=['requires_initial_approval'])
        row = self.registration('', payment_deadline=self.now + timedelta(hours=5))
        self.assertTrue(remind_payment(row.pk, now=self.now))
        self.assertFalse(remind_payment(row.pk, now=self.now))
        self.assertEqual(row.notifications.filter(kind='payment_reminder').count(), 1)
        Payment.objects.create(registration=row, amount=100, status=Payment.Status.PENDING,
                               method=Payment.Method.CARD, receipt=image_upload())
        self.assertFalse(remind_payment(row.pk, now=self.now))

    def test_expiration_waits_for_bale_transaction_inquiry(self):
        self.program.requires_initial_approval = False
        self.program.save(update_fields=['requires_initial_approval'])
        row = self.registration('', payment_deadline=self.now - timedelta(seconds=1))
        Payment.objects.create(registration=row, amount=100, status=Payment.Status.PENDING,
                               method=Payment.Method.BALE, external_transaction_id='late-tx')
        self.assertFalse(expire_registration(row.pk, now=self.now))
        row.refresh_from_db()
        self.assertEqual(row.status, Registration.Status.AWAITING_PAYMENT)

    @patch('registrations.expiration.timezone.now')
    def test_command_ignores_initial_approval_even_after_old_deadline(self, mocked_now):
        mocked_now.return_value = self.now
        self.registration('awaiting_initial_approval',
                          initial_approval_deadline=self.now - timedelta(seconds=1))
        management.call_command('expire_pending_registrations', verbosity=0, stdout=io.StringIO())
        management.call_command('expire_pending_registrations', verbosity=0, stdout=io.StringIO())
        self.assertEqual(Registration.objects.filter(review_state='awaiting_initial_approval').count(), 1)


class TwoStepExpirationConcurrencyTests(TransactionTestCase):
    reset_sequences = True

    def test_expiration_is_idempotent_under_repeated_workers(self):
        now = timezone.now()
        program = Program.objects.create(title='Race', description='test', status='published',
                                         registration_open=True, price=100,
                                         requires_initial_approval=True)
        row = Registration.objects.create(program=program, full_name='Person', phone='09123456789',
                                          amount=100, status='awaiting_payment',
                                          review_state='awaiting_receipt',
                                          payment_deadline=now - timedelta(seconds=1))
        self.assertTrue(expire_registration(row.pk, now=now))
        self.assertFalse(expire_registration(row.pk, now=now))
