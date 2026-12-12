from unittest.mock import patch

from django.db import transaction
from django.test import override_settings
from django.urls import reverse

from core.testing import MediaAPITestCase, image_upload
from programs.models import Program, FormField
from registrations.models import Registration, RegistrationNotification, OTPChallenge
from registrations.notifications import queue_notification, deliver
from registrations.tests.access import access_headers
from payments.models import Payment, PaymentConfiguration


@override_settings(DEBUG=True,DJANGO_ENV='development',OTP_PROVIDER='console',OTP_DEVELOPMENT_EXPLICIT=True)
class RegistrationNotificationTests(MediaAPITestCase):
    def setUp(self):
        super().setUp()
        self.program=Program.objects.create(title='Notification program',description='Text',status='published',registration_open=True,login_required=False)
        FormField.objects.create(program=self.program,key='mobile',label='Mobile',kind='phone',system_role='registrant_mobile')
        PaymentConfiguration.objects.create(card_enabled=True,card_number='6037991234567890',card_holder='Test')

    def create(self,price=100):
        self.program.price=price;self.program.save()
        with patch('registrations.otp_providers.print') as output,self.captureOnCommitCallbacks(execute=True):
            response=self.client.post(reverse('registration-list'),{'program':self.program.pk,'answers':{'mobile':'+98 912 345 6789'}})
        self.assertEqual(response.status_code,201,response.data)
        self.row=Registration.objects.get(pk=response.data['id'])
        return output

    def receipt(self):
        with patch('registrations.otp_providers.print') as output,self.captureOnCommitCallbacks(execute=True):
            result=self.client.post(reverse('payment-card-receipts'),{'registration':str(self.row.pk),'receipt':image_upload()},format='multipart',**access_headers(self.row))
        self.assertEqual(result.status_code,201,result.data)
        return output

    def decision(self,action,**extra):
        self.as_staff()
        with patch('registrations.otp_providers.print') as output,self.captureOnCommitCallbacks(execute=True):
            result=self.client.post(reverse('registration-decision',args=[self.row.pk]),{'action':action,**extra})
        self.assertEqual(result.status_code,200,result.data)
        return output

    def test_free_registration_confirmation_once(self):
        output=self.create(0)
        self.assertEqual(self.row.status,'confirmed');self.assertEqual(self.row.phone,'09123456789')
        self.assertEqual(output.call_count,1)
        self.assertIn(self.row.tracking_code,output.call_args.args[0])
        self.assertIn('مسجدالمهدی',output.call_args.args[0])
        self.assertFalse(self.decision('approve').called)
        self.assertEqual(RegistrationNotification.objects.count(),1)

    def test_paid_creation_receipt_and_approval_deduplicated(self):
        self.assertIn('مبلغ قابل پرداخت',self.create().call_args.args[0])
        self.assertIn('مسجدالمهدی',self.receipt().call_args.args[0])
        self.assertEqual(self.decision('approve').call_count,1)
        self.assertFalse(self.decision('approve').called)
        self.assertEqual(list(self.row.notifications.values_list('kind',flat=True)),['paid_created','receipt_received','approved'])
        self.assertEqual(self.row.notifications.filter(status='sent').count(),3)

    def test_two_step_creation_announces_review_instead_of_payment(self):
        self.program.requires_initial_approval=True; self.program.save(update_fields=['requires_initial_approval'])
        output=self.create()
        self.assertEqual(self.row.notifications.filter(kind='awaiting_initial_approval').count(),1)
        self.assertFalse(self.row.notifications.filter(kind='paid_created').exists())

    def test_correction_receipt_and_information_no_duplicate_or_private_details(self):
        self.create();self.receipt()
        details=dict(reason='invalid_receipt',scopes=['receipt'],public_message='PRIVATE-PERSONAL',internal_note='PRIVATE-NOTE')
        output=self.decision('correct',**details)
        self.assertIn('مسجدالمهدی',output.call_args.args[0])
        self.assertNotIn('PRIVATE',output.call_args.args[0]);self.assertFalse(self.decision('correct',**details).called)
        self.row.refresh_from_db()
        with patch('registrations.otp_providers.print'),self.captureOnCommitCallbacks(execute=True):
            from registrations.review import correct
            correct(registration_id=self.row.pk,actor=self.staff,receipt=image_upload(),enforce_access=True)
        output=self.decision('correct',reason='wrong_information',scopes=['answers','group']) if self.program.capacity_mode=='segmented' else self.decision('correct',reason='wrong_information',scopes=['answers'])
        self.assertIn('مسجدالمهدی',output.call_args.args[0])

    def test_rejection_cancellation_and_repeat_are_single_notifications(self):
        for action,kind in [('reject','rejected'),('cancel','cancelled')]:
            self.as_guest();self.create(0)
            output=self.decision(action,reason='ineligible',public_message='PRIVATE',internal_note='PRIVATE')
            self.assertEqual(output.call_count,1);self.assertNotIn('PRIVATE',output.call_args.args[0])
            self.assertFalse(self.decision(action,reason='ineligible').called)
            self.assertEqual(self.row.notifications.filter(kind=kind).count(),1)

    @override_settings(REGISTRATION_NOTIFICATION_RETRY_DELAY_SECONDS=0)
    def test_provider_failure_preserves_registration_receipt_and_records_retry(self):
        with patch('registrations.otp_providers.DevelopmentConsoleProvider.send_message',side_effect=RuntimeError('private provider detail')):
            self.create()
        self.assertTrue(Registration.objects.exists());self.assertEqual(Payment.objects.count(),0)
        self.assertEqual(self.row.notifications.filter(status='failed').count(),1)
        row=self.row.notifications.first()
        with patch('registrations.otp_providers.print') as output:
            self.assertFalse(deliver(row.pk))
            self.assertTrue(deliver(row.pk,retry=True))
            self.assertFalse(deliver(row.pk,retry=True))
        self.assertEqual(output.call_count,1)
        self.receipt()
        row.refresh_from_db();self.assertEqual(row.attempts,2)

    def test_notifications_never_send_before_commit_and_rollback_removes_outbox(self):
        self.create()
        with patch('registrations.otp_providers.print') as output:
            try:
                with transaction.atomic():
                    queue_notification(self.row,'rollback','rejected')
                    output.assert_not_called()
                    raise RuntimeError()
            except RuntimeError: pass
        self.assertFalse(self.row.notifications.filter(event_key='rollback').exists())

    def test_missing_mobile_skips_notification_without_failing_manager(self):
        self.create(0);self.row.phone='';self.row.save()
        output=self.decision('reject',reason='ineligible')
        output.assert_not_called()
        self.assertEqual(self.row.notifications.get(kind='rejected').status,'skipped')
        self.row.refresh_from_db();self.assertEqual(self.row.status,'cancelled')

    def test_console_forbidden_in_production_for_all_messages(self):
        with override_settings(DEBUG=False,DJANGO_ENV='production'),patch('registrations.otp_providers.print') as output:
            self.create();self.receipt()
            result=self.client.post(reverse('registration-otp-request'),{'tracking_code':self.row.tracking_code,'mobile':self.row.phone})
        self.assertEqual(result.status_code,503);output.assert_not_called()
        self.assertFalse(OTPChallenge.objects.exists())
        self.assertEqual(self.row.notifications.filter(status='failed').count(),2)

    def test_notifications_only_visible_to_staff(self):
        self.create()
        self.assertEqual(self.client.get(reverse('registration-detail',args=[self.row.pk]),**access_headers(self.row)).data['notifications'],[])
        self.as_staff()
        data=self.client.get(reverse('registration-detail',args=[self.row.pk])).data
        self.assertEqual(data['notifications'][0]['status'],'sent')
        self.assertNotIn('text',data['notifications'][0])

    def test_failed_otp_send_rolls_back_challenge_without_fake_success(self):
        self.create()
        with patch('registrations.otp_providers.DevelopmentConsoleProvider.send',side_effect=RuntimeError('delivery failed')):
            result=self.client.post(reverse('registration-otp-request'),{'tracking_code':self.row.tracking_code,'mobile':self.row.phone})
        self.assertEqual(result.status_code,503)
        self.assertNotIn('challenge_id',result.data)
        self.assertFalse(OTPChallenge.objects.exists())

    def test_group_correction_sends_information_message_and_new_review_can_notify_again(self):
        self.program.capacity_mode='segmented';self.program.women_enabled=True;self.program.men_enabled=True
        self.program.women_capacity=5;self.program.men_capacity=5;self.program.save()
        self.row=Registration.objects.create(program=self.program,phone='09123456789',amount=0,status='confirmed',review_state='approved',registration_group='men')
        message=self.decision('correct',reason='wrong_group',scopes=['group'])
        self.assertIn('مسجدالمهدی',message.call_args.args[0])
        with patch('registrations.otp_providers.print'),self.captureOnCommitCallbacks(execute=True):
            from registrations.review import correct
            correct(registration_id=self.row.pk,actor=self.staff,registration_group='women',enforce_access=True)
        self.assertEqual(self.decision('approve').call_count,1)
        self.decision('correct',reason='wrong_group',scopes=['group'])
        with patch('registrations.otp_providers.print'),self.captureOnCommitCallbacks(execute=True):
            correct(registration_id=self.row.pk,actor=self.staff,registration_group='men',enforce_access=True)
        self.assertEqual(self.decision('approve').call_count,1)
        self.assertEqual(self.row.notifications.filter(kind='approved').count(),2)
