import time
from datetime import timedelta
from unittest.mock import patch

from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from django.core.cache import cache
from rest_framework.throttling import AnonRateThrottle

from core.testing import MediaAPITestCase, image_upload
from programs.models import Program, FormField
from programs.form_schema import form_snapshot
from registrations.models import Registration, OTPChallenge
from registrations.throttles import OTPSendThrottle, OTPVerifyThrottle
from payments.models import Payment, PaymentConfiguration


@override_settings(DEBUG=True,DJANGO_ENV='development',OTP_PROVIDER='console',OTP_DEVELOPMENT_EXPLICIT=True)
class PublicTrackingTests(MediaAPITestCase):
    def setUp(self):
        super().setUp()
        self.program=Program.objects.create(title='Public program',description='Text',status='published',registration_open=True,login_required=False)
        FormField.objects.create(program=self.program,key='contact',label='Contact',kind='phone',system_role='registrant_mobile')
        FormField.objects.create(program=self.program,key='note',label='Private',kind='text',required=False)
        self.row=Registration.objects.create(program=self.program,full_name='PRIVATE-NAME',phone='09123456789',email='private@example.invalid',
            amount=100,status='awaiting_payment',answers={'contact':'09123456789','note':'PRIVATE-ANSWER'},form_snapshot=form_snapshot(self.program.fields.all()))
        self.status_url=reverse('registration-public-status'); self.send_url=reverse('registration-otp-request')
        self.verify_url=reverse('registration-otp-verify'); self.resend_url=reverse('registration-otp-resend')

    def lookup(self):
        return self.client.post(self.status_url,{'tracking_code':self.row.tracking_code})

    def issue(self,resend=None):
        with patch('registrations.otp_providers.print') as console:
            payload={'tracking_code':self.row.tracking_code,'mobile':self.row.phone}
            if resend: payload['challenge_id']=resend
            response=self.client.post(self.resend_url if resend else self.send_url,payload)
        import re
        match=re.search(r'code=([0-9]{6})',console.call_args.args[0]) if console.called else None
        return response,match.group(1) if match else None

    def test_code_only_lookup_is_safe_and_does_not_issue_otp(self):
        with patch('registrations.otp.get_provider') as provider:
            response=self.lookup()
        self.assertEqual(response.status_code,200,response.data)
        self.assertEqual(set(response.data),{'tracking_code','program_title','amount','state','status_label','message','reason','details_require_otp','actions','deadline','expired_at','bale_pending_verification','bale_guest_grant'})
        self.assertEqual(response.data['state'],'awaiting_receipt')
        self.assertEqual(response.data['actions'],[{'key':'receipt','label':'ارسال رسید'}])
        for private in [str(self.row.pk),'PRIVATE-NAME','PRIVATE-ANSWER',self.row.phone,self.row.email]:
            self.assertNotIn(private,str(response.data))
        provider.assert_not_called();self.assertFalse(OTPChallenge.objects.exists())
        self.assertEqual(response['Cache-Control'],'private, no-store')
        stale_login=self.client.post(self.status_url,{'tracking_code':self.row.tracking_code},HTTP_AUTHORIZATION='Token expired-session')
        self.assertEqual(stale_login.status_code,200)
        self.assertEqual(stale_login.data,response.data)

    def test_rejection_reason_is_standard_only_and_never_leaks_free_text(self):
        self.as_staff()
        self.client.post(reverse('registration-decision',args=[self.row.pk]),{'action':'reject','reason':'wrong_information',
            'public_message':'PRIVATE-NAME 09123456789 حساس','internal_note':'PRIVATE-INTERNAL'})
        self.as_guest(); response=self.lookup()
        self.assertEqual(response.data['state'],'rejected')
        self.assertEqual(response.data['reason'],'اطلاعات فردی اشتباه')
        self.assertTrue(response.data['details_require_otp'])
        self.assertNotIn('PRIVATE',str(response.data));self.assertNotIn(self.row.phone,str(response.data))

    def test_correction_actions_only_match_scopes_and_private_details_are_hidden(self):
        self.row.review_state='needs_correction';self.row.correction_scopes=['receipt','answers','group']
        self.row.public_message='PRIVATE-INFORMATION'
        self.row.review_history=[{'action':'correct','reason':'wrong_group','public_message':'PRIVATE','internal_note':'PRIVATE-INTERNAL'}]
        self.row.save()
        response=self.lookup()
        self.assertEqual(response.data['state'],'needs_correction')
        self.assertEqual([item['label'] for item in response.data['actions']],['اصلاح رسید','اصلاح اطلاعات','اصلاح گروه'])
        self.assertEqual(response.data['reason'],'انتخاب گروه نامناسب')
        self.assertNotIn('PRIVATE',str(response.data))

    def test_all_statuses_and_waiting_payment_review(self):
        for status,review,state in [('confirmed','approved','approved'),('cancelled','','cancelled'),('cancelled','rejected','rejected'),('awaiting_payment','awaiting_review','awaiting_review')]:
            with self.subTest(state=state):
                self.row.status=status;self.row.review_state=review;self.row.save()
                self.assertEqual(self.lookup().data['state'],state)
        self.row.status='awaiting_payment';self.row.review_state='';self.row.save()
        Payment.objects.create(registration=self.row,amount=100,status='pending',receipt=image_upload())
        self.assertEqual(self.lookup().data['state'],'awaiting_review')

    def test_pending_bale_stays_payable_and_is_not_receipt_review(self):
        Payment.objects.create(registration=self.row, amount=100, method='bale', status='pending',
                               expires_at=timezone.now() + timedelta(minutes=10), error_code='awaiting_bale_inquiry')
        response=self.lookup()
        self.assertEqual(response.data['state'], 'awaiting_receipt')
        self.assertTrue(response.data['bale_pending_verification'])
        self.assertEqual([item['key'] for item in response.data['actions']], ['receipt'])

    def test_code_only_cannot_view_answers_upload_receipt_or_correct(self):
        self.assertEqual(self.lookup().status_code,200)
        headers={'HTTP_X_REGISTRATION_TOKEN':self.row.tracking_code}
        self.assertEqual(self.client.get(reverse('registration-detail',args=[self.row.pk]),**headers).status_code,401)
        self.assertEqual(self.client.post(reverse('registration-correction',args=[self.row.pk]),{'answers':{}},**headers).status_code,401)
        self.assertEqual(self.client.post(reverse('payment-card-receipts'),{'registration':str(self.row.pk),'receipt':image_upload()},format='multipart',**headers).status_code,401)

    def test_logged_in_owner_still_needs_otp_and_account_list_hides_answers(self):
        self.row.user=self.user;self.row.save()
        self.as_user()
        data=self.client.get(reverse('registration-list')).data['results'][0]
        for private in ['answers','form_snapshot','phone','email','attachments','payments']:
            self.assertNotIn(private,data)
        self.assertEqual(self.client.get(reverse('registration-detail',args=[self.row.pk])).status_code,403)
        sent,code=self.issue()
        self.assertEqual(self.client.post(self.verify_url,{'challenge_id':sent.data['challenge_id'],'otp':code}).status_code,200)
        self.assertEqual(self.client.get(reverse('registration-detail',args=[self.row.pk])).status_code,200)

    def test_first_send_succeeds_even_when_shared_anonymous_cache_is_full(self):
        throttle=AnonRateThrottle()
        key=throttle.cache_format % {'scope':throttle.scope,'ident':'127.0.0.1'}
        cache.set(key,[time.time()]*120,3600)
        self.assertEqual(self.lookup().status_code,200)
        sent,code=self.issue()
        self.assertEqual(sent.status_code,200,sent.data);self.assertIsNotNone(code)
        verified=self.client.post(self.verify_url,{'challenge_id':sent.data['challenge_id'],'otp':code})
        self.assertEqual(verified.status_code,200,verified.data)
        self.assertEqual(self.client.get(reverse('registration-detail',args=[self.row.pk])).status_code,200)
        PaymentConfiguration.objects.create(card_enabled=True,card_number='6037991234567890',card_holder='Test')
        self.assertEqual(self.client.get(reverse('payment-settings')).status_code,200)
        receipt=self.client.post(reverse('payment-card-receipts'),{'registration':str(self.row.pk),'receipt':image_upload()},format='multipart')
        self.assertEqual(receipt.status_code,201,receipt.data)
        self.assertEqual(len(cache.get(key)),120)

    def test_lookup_limit_never_consumes_send_budget(self):
        for _ in range(30): self.assertEqual(self.lookup().status_code,200)
        limited=self.lookup()
        self.assertEqual(limited.status_code,429)
        self.assertEqual(limited.data['code'],'status_lookup_rate')
        self.assertFalse(OTPChallenge.objects.exists())
        self.assertEqual(self.issue()[0].status_code,200)

    def test_resend_has_specific_message_real_remaining_wait_and_expires(self):
        start=timezone.now()
        with patch('registrations.otp.timezone.now',return_value=start): first,code=self.issue()
        with patch('registrations.otp.timezone.now',return_value=start+timedelta(seconds=10)):
            early,_=self.issue(resend=first.data['challenge_id'])
        self.assertEqual(early.status_code,429)
        self.assertEqual(early.data['code'],'otp_resend_wait')
        self.assertEqual(int(early['Retry-After']),50)
        self.assertIn('50',early.data['detail'])
        self.assertEqual(OTPChallenge.objects.count(),1)
        with patch('registrations.otp.timezone.now',return_value=start+timedelta(seconds=61)):
            second,newcode=self.issue(resend=first.data['challenge_id'])
        self.assertEqual(second.status_code,200,second.data)
        self.assertIsNotNone(newcode);self.assertEqual(OTPChallenge.objects.count(),2)

    def test_fifteen_minute_send_threshold_and_expiry(self):
        start=timezone.now()
        for index in range(5):
            with patch('registrations.otp.timezone.now',return_value=start+timedelta(seconds=61*index)):
                self.assertEqual(self.issue()[0].status_code,200)
        with patch('registrations.otp.timezone.now',return_value=start+timedelta(seconds=305)):
            limited,_=self.issue()
        self.assertEqual(limited.status_code,429);self.assertEqual(limited.data['code'],'otp_send_quota')
        self.assertEqual(OTPChallenge.objects.count(),5)
        with patch('registrations.otp.timezone.now',return_value=start+timedelta(seconds=901)):
            self.assertEqual(self.issue()[0].status_code,200)

    def test_verify_burst_and_resend_have_independent_cache_keys(self):
        sent,code=self.issue()
        for throttle in [OTPSendThrottle(),OTPVerifyThrottle()]:
            cache.set(throttle.cache_format % {'scope':throttle.scope,'ident':'127.0.0.1'},[time.time()]*throttle.num_requests,throttle.duration)
        blocked=self.client.post(self.verify_url,{'challenge_id':sent.data['challenge_id'],'otp':code})
        self.assertEqual(blocked.status_code,429);self.assertEqual(blocked.data['code'],'otp_verify_rate')
        OTPChallenge.objects.update(created_at=timezone.now()-timedelta(seconds=61))
        resent,newcode=self.issue(resend=sent.data['challenge_id'])
        self.assertEqual(resent.status_code,200,resent.data)
        with patch('registrations.throttles.OTPVerifyThrottle.timer',return_value=time.time()+61):
            verified=self.client.post(self.verify_url,{'challenge_id':resent.data['challenge_id'],'otp':newcode})
        self.assertEqual(verified.status_code,200,verified.data)

    def test_verification_attempts_do_not_consume_actual_send_quota(self):
        sent,code=self.issue();wrong=f'{(int(code)+1)%1000000:06d}'
        for _ in range(5): self.assertEqual(self.client.post(self.verify_url,{'challenge_id':sent.data['challenge_id'],'otp':wrong}).status_code,400)
        challenge=OTPChallenge.objects.get();self.assertEqual(challenge.attempts,5)
        self.assertEqual(OTPChallenge.objects.count(),1)
        self.assertEqual(self.lookup().status_code,200)
        OTPChallenge.objects.update(created_at=timezone.now()-timedelta(seconds=61))
        self.assertEqual(self.issue(resend=sent.data['challenge_id'])[0].status_code,200)

    def test_expired_wrong_and_consumed_codes_have_different_errors(self):
        sent,code=self.issue();wrong=f'{(int(code)+1)%1000000:06d}'
        bad=self.client.post(self.verify_url,{'challenge_id':sent.data['challenge_id'],'otp':wrong})
        self.assertIn('نامعتبر',str(bad.data['otp']))
        OTPChallenge.objects.update(expires_at=timezone.now()-timedelta(seconds=1))
        expired=self.client.post(self.verify_url,{'challenge_id':sent.data['challenge_id'],'otp':code})
        self.assertIn('دو دقیقه',str(expired.data['otp']))
        OTPChallenge.objects.update(created_at=timezone.now()-timedelta(seconds=61))
        fresh,newcode=self.issue(resend=sent.data['challenge_id'])
        self.assertEqual(self.client.post(self.verify_url,{'challenge_id':fresh.data['challenge_id'],'otp':newcode}).status_code,200)
        used=self.client.post(self.verify_url,{'challenge_id':fresh.data['challenge_id'],'otp':newcode})
        self.assertIn('قبلاً مصرف',str(used.data['otp']))
