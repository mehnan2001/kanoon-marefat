import re
import time
from datetime import timedelta
from unittest.mock import patch

from django.test import override_settings, TransactionTestCase
from django.urls import reverse
from django.utils import timezone
from django.db import connection
from django.db import connections
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from rest_framework.exceptions import ValidationError, Throttled
from django.db.migrations.executor import MigrationExecutor
from rest_framework.test import APIClient

from core.testing import MediaAPITestCase, image_upload
from programs.models import Program, FormField
from programs.serializers import FormFieldSerializer
from registrations.models import Registration, OTPChallenge
from registrations.otp import cookie_name, digest
from payments.models import PaymentConfiguration, Payment


@override_settings(DEBUG=True,DJANGO_ENV='development',OTP_PROVIDER='console',OTP_DEVELOPMENT_EXPLICIT=True)
class OTPTrackingTests(MediaAPITestCase):
    def setUp(self):
        super().setUp()
        self.program=Program.objects.create(title='OTP',description='Text',status='published',registration_open=True,login_required=False)
        self.mobile=FormField.objects.create(program=self.program,key='contact',label='Contact',kind='phone',system_role='registrant_mobile',required=False)
        response=self.client.post(reverse('registration-list'),{'program':self.program.pk,'answers':{'contact':'+98 9123456789'}})
        self.assertEqual(response.status_code,201,response.data)
        self.registration=Registration.objects.get(pk=response.data['id']); self.created=response.data
        self.request_url=reverse('registration-otp-request'); self.verify_url=reverse('registration-otp-verify')

    def issue(self,code=None,mobile=None,**extra):
        with patch('registrations.otp_providers.print') as console:
            response=self.client.post(self.request_url,{'tracking_code':code or self.registration.tracking_code,
                'mobile':mobile or self.registration.phone},**extra)
        printed=console.call_args.args[0] if console.called else ''
        match=re.search(r'code=([0-9]{6})',printed)
        return response,match.group(1) if match else None

    def verify(self,response,code):
        return self.client.post(self.verify_url,{'challenge_id':response.data['challenge_id'],'otp':code})

    def test_tracking_code_unique_and_leading_zero_collision_retry(self):
        with patch('registrations.models.secrets.randbelow',side_effect=[42,42,43]):
            first=Registration.objects.create(program=self.program,amount=0,status='confirmed')
            second=Registration.objects.create(program=self.program,amount=0,status='confirmed')
        self.assertEqual(first.tracking_code,'0000000042'); self.assertEqual(second.tracking_code,'0000000043')
        first.status='cancelled'; first.save(); first.refresh_from_db()
        self.assertEqual(first.tracking_code,'0000000042')

    def test_new_bound_registration_has_no_private_secret_bypass(self):
        self.assertRegex(self.registration.tracking_code,r'^[0-9]{10}$')
        self.assertEqual(self.registration.phone,'09123456789')
        self.assertNotIn('tracking_token',self.created)
        self.assertEqual(self.client.get(reverse('registration-detail',args=[self.registration.pk])).status_code,401)
        self.assertEqual(self.client.get(reverse('registration-detail',args=[self.registration.pk]),HTTP_X_REGISTRATION_TOKEN=self.registration.tracking_code).status_code,401)

    def test_otp_hash_expiry_and_no_api_disclosure(self):
        response,code=self.issue()
        self.assertEqual(response.status_code,200,response.data)
        self.assertRegex(code,r'^[0-9]{6}$')
        challenge=OTPChallenge.objects.get()
        self.assertNotEqual(challenge.code_hash,code)
        self.assertEqual(challenge.code_hash,digest('challenge:'+str(challenge.pk),code))
        self.assertLessEqual((challenge.expires_at-challenge.created_at).total_seconds(),120)
        self.assertEqual(set(response.data),{'challenge_id','expires_in','resend_after','message'})
        self.assertNotIn(code,response.data.values())

    def test_expired_code_rejected(self):
        response,code=self.issue(); OTPChallenge.objects.update(expires_at=timezone.now()-timedelta(seconds=1))
        self.assertEqual(self.verify(response,code).status_code,400)

    def test_five_wrong_attempts_persist_and_lock_challenge(self):
        response,code=self.issue(); wrong=f'{(int(code)+1)%1000000:06d}'
        for _ in range(5): self.assertEqual(self.verify(response,wrong).status_code,400)
        challenge=OTPChallenge.objects.get(); self.assertEqual(challenge.attempts,5)
        self.assertIsNotNone(challenge.invalidated_at)
        self.assertEqual(self.verify(response,code).status_code,400)

    def test_success_one_time_cookie_scoped_and_expires(self):
        response,code=self.issue(); verified=self.verify(response,code)
        self.assertEqual(verified.status_code,200,verified.data)
        cookie=verified.cookies[cookie_name(self.registration.pk)]
        self.assertTrue(cookie['httponly']); self.assertEqual(cookie['samesite'],'Strict')
        self.assertEqual(verified.data['expires_in'],900)
        detail=reverse('registration-detail',args=[self.registration.pk])
        self.assertEqual(self.client.get(detail).status_code,200)
        self.assertEqual(self.verify(response,code).status_code,400)
        other=Registration.objects.create(program=self.program,phone=self.registration.phone,amount=0,status='confirmed')
        self.assertEqual(self.client.get(reverse('registration-detail',args=[other.pk])).status_code,401)
        other_receipt=Payment.objects.create(registration=other,amount=100,receipt=image_upload())
        self.assertEqual(self.client.get(reverse('payment-receipt',args=[other_receipt.pk])).status_code,401)
        future=time.time()+901
        with patch('django.core.signing.time.time',return_value=future):
            self.assertEqual(self.client.get(detail).status_code,401)

    def test_resend_wait_and_invalidating_old_code(self):
        first,code=self.issue()
        self.assertEqual(self.issue()[0].status_code,429)
        OTPChallenge.objects.update(created_at=timezone.now()-timedelta(seconds=61))
        second,newcode=self.issue(); self.assertEqual(second.status_code,200)
        self.assertEqual(self.verify(first,code).status_code,400)
        self.assertEqual(self.verify(second,newcode).status_code,200)

    def test_invalid_pairs_fail_without_challenge_or_delivery(self):
        for code,mobile in [('0000000000','09123456789'),(self.registration.tracking_code,'09129999999')]:
            response,otp=self.issue(code=code,mobile=mobile)
            self.assertEqual(response.status_code,400,response.data)
            self.assertEqual(response.data['code'],'otp_contact_mismatch')
            self.assertNotIn('challenge_id',response.data)
            self.assertIsNone(otp)
        response,otp=self.issue(mobile='invalid')
        self.assertEqual(response.status_code,400)
        self.assertEqual(response.data['code'],'invalid_mobile')
        self.assertFalse(OTPChallenge.objects.exists())

    def test_request_limits_by_mobile_scope_and_ip(self):
        response,_=self.issue()
        self.assertEqual(self.issue(code='9999999999')[0].status_code,429)  # Same phone.
        self.assertEqual(self.issue(mobile='09120000000')[0].status_code,429)  # Same registration.
        OTPChallenge.objects.update(created_at=timezone.now()-timedelta(minutes=2))
        sample=OTPChallenge.objects.get()
        for _ in range(19):
            OTPChallenge.objects.create(registration=self.registration,mobile_digest='other',scope_digest='other',ip_digest=sample.ip_digest,
                code_hash='unused',expires_at=timezone.now(),created_at=timezone.now())
        self.assertEqual(self.issue(code='7777777777',mobile='09129999999')[0].status_code,429)

    def test_console_forbidden_outside_explicit_development(self):
        for values in [{'DEBUG':False},{'DJANGO_ENV':'production'},{'OTP_DEVELOPMENT_EXPLICIT':False},{'OTP_PROVIDER':''},{'OTP_PROVIDER':'sms'}]:
            with self.subTest(values=values),override_settings(**values),patch('registrations.otp_providers.print') as output:
                self.assertEqual(self.issue()[0].status_code,503)
                output.assert_not_called()
        self.assertFalse(OTPChallenge.objects.exists())

    def test_mobile_role_mandatory_unique_and_profile_unchanged(self):
        self.assertEqual(self.client.post(reverse('registration-list'),{'program':self.program.pk,'answers':{}}).status_code,400)
        self.assertEqual(self.client.post(reverse('registration-list'),{'program':self.program.pk,'answers':{'contact':'02112345678'}}).status_code,400)
        self.user.phone_number='09120000000'; self.user.save(); self.as_user()
        response=self.client.post(reverse('registration-list'),{'program':self.program.pk,'answers':{'contact':'۰۹۱۲۹۹۹۹۹۹۹'}})
        self.assertEqual(response.status_code,201,response.data)
        self.user.refresh_from_db(); self.assertEqual(self.user.phone_number,'09120000000')
        self.as_staff()
        result=self.client.put(reverse('program-form-fields',args=[self.program.pk]),{'fields':[
            FormFieldSerializer(self.mobile).data,{'key':'second','label':'Second','kind':'phone','system_role':'registrant_mobile'}]})
        self.assertEqual(result.status_code,400)
        self.assertEqual(self.program.fields.count(),1)

    def test_activation_requires_mobile_and_active_mobile_cannot_be_removed(self):
        draft=Program.objects.create(title='Draft',description='Text')
        self.as_staff(); url=reverse('program-detail',args=[draft.pk])
        self.assertEqual(self.client.patch(url,{'status':'published','registration_open':True}).status_code,400)
        field=FormField.objects.create(program=draft,key='mobile',label='Mobile',kind='phone',system_role='registrant_mobile')
        self.assertEqual(self.client.patch(url,{'status':'published','registration_open':True}).status_code,200)
        self.assertEqual(self.client.put(reverse('program-form-fields',args=[draft.pk]),{'fields':[],'deleted_ids':[field.pk]}).status_code,400)

    def test_receipt_and_correction_after_otp_preserve_code(self):
        self.registration.amount=100; self.registration.status='awaiting_payment'; self.registration.save()
        PaymentConfiguration.objects.create(card_enabled=True,card_number='6037991234567890',card_holder='Test')
        response,code=self.issue(); self.assertEqual(self.verify(response,code).status_code,200)
        grant=self.client.cookies[cookie_name(self.registration.pk)].value
        receipt=self.client.post(reverse('payment-card-receipts'),{'registration':str(self.registration.pk),'receipt':image_upload()},format='multipart')
        self.assertEqual(receipt.status_code,201,receipt.data)
        old=self.registration.tracking_code
        self.as_staff()
        self.assertEqual(self.client.post(reverse('registration-decision',args=[self.registration.pk]),
            {'action':'correct','reason':'invalid_receipt','scopes':['receipt'],'public_message':'رسید اصلاح شود'}).status_code,200)
        self.as_guest()
        self.client.cookies[cookie_name(self.registration.pk)]=grant
        detail=self.client.get(reverse('registration-detail',args=[self.registration.pk]))
        self.assertIn('رسید اصلاح شود',detail.data['public_message'])
        result=self.client.post(reverse('registration-correction',args=[self.registration.pk]),{'receipt':image_upload('corrected.png')},format='multipart')
        self.assertEqual(result.status_code,200,result.data)
        self.registration.refresh_from_db(); self.assertEqual(self.registration.tracking_code,old)
        self.assertEqual(self.registration.review_state,'awaiting_review')
        self.as_staff()
        self.client.post(reverse('registration-decision',args=[self.registration.pk]),
            {'action':'reject','reason':'ineligible','public_message':'شرایط احراز نشد'})
        self.as_guest(); self.client.cookies[cookie_name(self.registration.pk)]=grant
        rejected=self.client.get(reverse('registration-detail',args=[self.registration.pk]))
        self.assertEqual(rejected.status_code,200,rejected.data)
        self.assertEqual(rejected.data['review_state'],'rejected')
        self.assertIn('شرایط احراز نشد',rejected.data['public_message'])

    def test_code_search_and_old_records_without_mobile(self):
        old=Registration.objects.create(program=self.program,phone='',amount=0,status='confirmed')
        self.as_staff()
        result=self.client.get(reverse('registration-list'),{'search':old.tracking_code})
        self.assertEqual(result.data['count'],1)
        self.assertFalse(result.data['results'][0]['sms_tracking_available'])
        self.assertEqual(result.data['results'][0]['tracking_code'],old.tracking_code)

    def test_legacy_link_and_phone_change_invalidate_otp_access(self):
        response,code=self.issue(); self.verify(response,code)
        grant=self.client.cookies[cookie_name(self.registration.pk)].value
        self.as_staff()
        self.client.post(reverse('registration-decision',args=[self.registration.pk]),{'action':'correct','reason':'wrong_information','scopes':['answers']})
        self.as_guest()
        self.client.cookies[cookie_name(self.registration.pk)]=grant
        result=self.client.post(reverse('registration-correction',args=[self.registration.pk]),{'answers':{'contact':'09129999999'}})
        self.assertEqual(result.status_code,200,result.data)
        self.assertEqual(self.client.get(reverse('registration-detail',args=[self.registration.pk])).status_code,401)
        legacy=Registration.objects.create(program=self.program,amount=0,status='confirmed')
        self.assertEqual(self.client.get(reverse('registration-detail',args=[legacy.pk]),HTTP_X_REGISTRATION_TOKEN='x'*43).status_code,401)

    def test_otp_forms_require_csrf_even_for_guests(self):
        strict=APIClient(enforce_csrf_checks=True)
        with patch('registrations.otp_providers.print') as output:
            self.assertEqual(strict.post(self.request_url,{'tracking_code':self.registration.tracking_code,'mobile':self.registration.phone}).status_code,403)
            output.assert_not_called()
        self.assertFalse(OTPChallenge.objects.exists())


class TrackingCodeMigrationTests(TransactionTestCase):
    def test_backfill_preserves_existing_data(self):
        target=('registrations','0004_registration_tracking_access_version_and_more')
        try:
            executor=MigrationExecutor(connection); executor.migrate([('registrations','0003_registration_correction_scopes_and_more')])
            apps=executor.loader.project_state([('registrations','0003_registration_correction_scopes_and_more')]).apps
            OldRegistration=apps.get_model('registrations','Registration')
            program=Program.objects.create(title='Legacy',description='Text')
            old=OldRegistration.objects.create(program_id=program.pk,phone='',amount=0,status='confirmed',answers={'old':'answer'},form_snapshot=[{'key':'old'}])
            token=old.tracking_token
            MigrationExecutor(connection).migrate([target])
            migrated=executor.loader.project_state([target]).apps.get_model('registrations','Registration').objects.get(pk=old.pk)
            self.assertRegex(migrated.tracking_code,r'^[0-9]{10}$')
            self.assertEqual(migrated.phone,''); self.assertEqual(migrated.tracking_token,token)
            self.assertEqual(migrated.answers,{'old':'answer'}); self.assertEqual(migrated.form_snapshot,[{'key':'old'}])
        finally:
            executor=MigrationExecutor(connection); executor.migrate(executor.loader.graph.leaf_nodes())


@override_settings(DEBUG=True,DJANGO_ENV='development',OTP_PROVIDER='console',OTP_DEVELOPMENT_EXPLICIT=True)
class OTPConcurrencyTests(TransactionTestCase):
    def setUp(self):
        if connection.vendor=='sqlite' and 'memory' in str(connection.settings_dict['NAME']):
            self.skipTest('Use RUN_BROWSER_TESTS=1 for file-backed SQLite concurrency.')
        program=Program.objects.create(title='Concurrent OTP',description='Text')
        self.registration=Registration.objects.create(program=program,phone='09123456789',amount=0,status='confirmed')

    def test_simultaneous_sends_are_limited(self):
        from registrations.otp import request_otp
        barrier=Barrier(2)
        def attempt(_):
            connections.close_all()
            try:
                barrier.wait(timeout=10)
                request_otp(tracking_code=self.registration.tracking_code,mobile=self.registration.phone,ip='127.0.0.1')
                return 'sent'
            except Throttled: return 'limited'
            finally: connections.close_all()
        with patch('registrations.otp_providers.print') as console,ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(attempt,range(2)))
        self.assertCountEqual(results,['sent','limited']); self.assertEqual(console.call_count,1)
        self.assertEqual(OTPChallenge.objects.count(),1)

    def test_simultaneous_verifications_only_consume_once(self):
        from registrations.otp import request_otp,verify_otp
        with patch('registrations.otp_providers.print') as console:
            challenge=request_otp(tracking_code=self.registration.tracking_code,mobile=self.registration.phone,ip='127.0.0.1')
        code=re.search(r'code=([0-9]{6})',console.call_args.args[0]).group(1)
        barrier=Barrier(2)
        def attempt(_):
            connections.close_all()
            try:
                barrier.wait(timeout=10); verify_otp(challenge_id=challenge.pk,code=code)
                return 'verified'
            except ValidationError: return 'used'
            finally: connections.close_all()
        with ThreadPoolExecutor(max_workers=2) as pool: results=list(pool.map(attempt,range(2)))
        self.assertCountEqual(results,['verified','used'])
