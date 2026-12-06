import uuid
from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch

from django.contrib.auth.models import AnonymousUser
from django.db import connection, connections, transaction, IntegrityError
from django.test import TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from datetime import timedelta
from rest_framework.exceptions import ValidationError

from core.testing import MediaAPITestCase
from programs.models import Program, FormField
from programs.form_schema import form_snapshot
from registrations.models import Registration, OTPChallenge
from registrations.identity import normalize_national_id
from registrations.services import register
from registrations.tests.access import access_headers


def national(seed=12345678):
    prefix=f'{seed:09d}'
    rem=sum(int(digit)*(10-index) for index,digit in enumerate(prefix))%11
    return prefix+str(rem if rem<2 else 11-rem)


class ParticipantTests(MediaAPITestCase):
    def setUp(self):
        super().setUp()
        self.program=Program.objects.create(title='Family',description='Text',status='published',registration_open=True,login_required=False,prevent_duplicate_national_id=True)
        self.identity=FormField.objects.create(program=self.program,key='identity',label='کد ملی',kind='text',system_role='national_id')
        FormField.objects.create(program=self.program,key='mobile',label='موبایل',kind='phone',system_role='registrant_mobile')
        self.url=reverse('registration-list')

    def submit(self,value=None,key=None,program=None):
        return self.client.post(self.url,{'program':(program or self.program).pk,'submission_key':str(key or uuid.uuid4()),
            'answers':{'identity':value or national(),'mobile':'09123456789'}})

    def test_validation_digits_zero_and_checksum(self):
        code=national()
        self.assertTrue(code.startswith('0'))
        for digits in ['۰۱۲۳۴۵۶۷۸۹','٠١٢٣٤٥٦٧٨٩','0123456789']:
            value=code.translate(str.maketrans('0123456789',digits))
            self.assertEqual(normalize_national_id(value),code)
        for value in ['0'*10,'1'*10,'123',code[:-1]+str((int(code[-1])+1)%10),1234567890]:
            with self.assertRaises(ValueError): normalize_national_id(value)

    def test_two_guests_same_phone_and_browser_independent_codes(self):
        first=self.submit();second=self.submit(national(12345679))
        self.assertEqual((first.status_code,second.status_code),(201,201))
        self.assertNotEqual(first.data['tracking_code'],second.data['tracking_code'])
        self.assertEqual(Registration.objects.values('phone').distinct().count(),1)

    def test_shared_account_allows_different_participants(self):
        self.as_user()
        self.assertEqual(self.submit().status_code,201)
        self.assertEqual(self.submit(national(12345679)).status_code,201)
        self.assertEqual(self.submit().status_code,400)

    def test_duplicate_active_states_and_non_disclosure(self):
        response=self.submit();row=Registration.objects.get()
        for status,review in [('awaiting_payment',''),('awaiting_payment','awaiting_review'),('awaiting_payment','needs_correction'),('confirmed','approved')]:
            row.status=status;row.review_state=review;row.save()
            rejected=self.submit()
            self.assertEqual(rejected.status_code,400,rejected.data)
            self.assertIn('identity',rejected.data['answers'])
            self.assertNotIn(row.tracking_code,str(rejected.data))
            self.assertNotIn(row.phone,str(rejected.data))

    def test_rejected_and_cancelled_allow_new_application(self):
        for review in ['rejected','']:
            response=self.submit();self.assertEqual(response.status_code,201)
            Registration.objects.filter(pk=response.data['id']).update(status='cancelled',review_state=review)
        self.assertEqual(self.submit().status_code,201)

    def test_same_identity_other_program_and_disabled_policy(self):
        self.submit()
        other=Program.objects.create(title='Other',description='Text',status='published',registration_open=True,login_required=False)
        for field in self.program.fields.all():
            field.pk=None;field.program=other;field.save()
        self.assertEqual(self.submit(program=other).status_code,201)
        self.assertEqual(self.submit(program=other).status_code,201)

    def test_retry_reuses_same_row_and_notification_even_when_full(self):
        self.program.capacity=1;self.program.save()
        key=uuid.uuid4();first=self.submit(key=key);second=self.submit(key=key)
        self.assertEqual(second.status_code,201,second.data)
        self.assertEqual(first.data['id'],second.data['id'])
        row=Registration.objects.get()
        self.assertEqual(row.notifications.count(),1)
        self.assertEqual(self.submit(national(12345679),key=key).status_code,400)
        row.public_message='PRIVATE-DECISION';row.answers['private']='PRIVATE-ANSWER';row.save()
        replay=self.submit(key=key)
        self.assertNotIn('PRIVATE',str(replay.data))
        self.assertNotIn('answers',replay.data)

    def test_activation_requires_exactly_one_required_identity_field(self):
        self.program.registration_open=False;self.program.save()
        self.identity.required=False;self.identity.save()
        self.as_staff()
        url=reverse('program-detail',args=[self.program.pk])
        self.assertEqual(self.client.patch(url,{'registration_open':True}).status_code,400)
        self.identity.required=True;self.identity.save()
        self.assertEqual(self.client.patch(url,{'registration_open':True}).status_code,200)

    def test_form_cannot_remove_required_identity_or_add_second_role(self):
        from programs.serializers import FormFieldSerializer
        self.as_staff();url=reverse('program-form-fields',args=[self.program.pk])
        fields=FormFieldSerializer(self.program.fields.all(),many=True).data
        fields[0]['required']=False
        self.assertEqual(self.client.put(url,{'fields':fields}).status_code,400)
        fields[0]['required']=True
        fields.append({'key':'second','kind':'text','label':'Second','system_role':'national_id'})
        self.assertEqual(self.client.put(url,{'fields':fields}).status_code,400)
        self.assertEqual(self.program.fields.count(),2)

    def test_policy_enable_checks_existing_answers_without_rewriting_snapshots(self):
        self.program.prevent_duplicate_national_id=False;self.program.save()
        first=self.submit();self.submit()
        before=list(Registration.objects.values('answers','form_snapshot','tracking_code'))
        self.as_staff();url=reverse('program-detail',args=[self.program.pk])
        self.assertEqual(self.client.patch(url,{'prevent_duplicate_national_id':True}).status_code,400)
        self.assertEqual(before,list(Registration.objects.values('answers','form_snapshot','tracking_code')))
        Registration.objects.exclude(pk=first.data['id']).update(status='cancelled')
        self.assertEqual(self.client.patch(url,{'prevent_duplicate_national_id':True}).status_code,200)
        self.assertIsNotNone(Registration.objects.get(pk=first.data['id']).participant_key)

    def test_correction_cannot_use_another_active_identity(self):
        first=self.submit();second=self.submit(national(12345679))
        row=Registration.objects.get(pk=second.data['id']);snapshot=deepcopy(row.form_snapshot)
        self.as_staff()
        self.client.post(reverse('registration-decision',args=[row.pk]),{'action':'correct','reason':'wrong_information','scopes':['answers']})
        self.as_guest()
        url=reverse('registration-correction',args=[row.pk])
        data={'answers':{'identity':national(),'mobile':row.phone}}
        rejected=self.client.post(url,data,**access_headers(row))
        self.assertEqual(rejected.status_code,400,rejected.data)
        data['answers']['identity']=national(12345680)
        self.assertEqual(self.client.post(url,data,**access_headers(row)).status_code,200)
        row.refresh_from_db();self.assertEqual(row.form_snapshot,snapshot)
        self.assertEqual(row.tracking_code,second.data['tracking_code'])

    def test_database_constraint_and_public_privacy(self):
        first=self.submit();row=Registration.objects.get()
        with self.assertRaises(IntegrityError),transaction.atomic():
            Registration.objects.create(program=self.program,participant_key=row.participant_key,amount=0,status='confirmed')
        public=self.client.post(reverse('registration-public-status'),{'tracking_code':row.tracking_code})
        self.assertNotIn(national(),str(public.data))
        self.assertNotIn(national(),row.notifications.get().text)
        self.assertNotIn('participant_key',first.data)

    @override_settings(DEBUG=True,DJANGO_ENV='development',OTP_PROVIDER='console',OTP_DEVELOPMENT_EXPLICIT=True)
    def test_same_phone_otp_is_scoped_to_each_registration(self):
        import re
        self.submit();self.submit(national(12345679));rows=list(Registration.objects.all())
        for index,row in enumerate(rows):
            if index: OTPChallenge.objects.update(created_at=timezone.now()-timedelta(seconds=61))
            with patch('registrations.otp_providers.print') as output:
                sent=self.client.post(reverse('registration-otp-request'),{'tracking_code':row.tracking_code,'mobile':row.phone})
            self.assertEqual(sent.status_code,200,sent.data)
            code=re.search(r'code=([0-9]{6})',output.call_args.args[0]).group(1)
            self.assertEqual(self.client.post(reverse('registration-otp-verify'),{'challenge_id':sent.data['challenge_id'],'otp':code}).status_code,200)
            if not index:
                self.assertEqual(self.client.get(reverse('registration-detail',args=[rows[1].pk])).status_code,401)
        self.assertEqual(OTPChallenge.objects.filter(consumed_at__isnull=False).count(),2)


class ConcurrentParticipantTests(TransactionTestCase):
    def attempt_pair(self,same_key):
        if connection.vendor=='sqlite' and 'memory' in str(connection.settings_dict['NAME']): self.skipTest('Run with RUN_BROWSER_TESTS=1 for file SQLite.')
        program=Program.objects.create(title='Race',description='Text',status='published',registration_open=True,login_required=False,prevent_duplicate_national_id=True)
        FormField.objects.create(program=program,key='identity',label='ID',kind='text',system_role='national_id')
        keys=[uuid.uuid4(),uuid.uuid4()]
        if same_key: keys[1]=keys[0]
        barrier=Barrier(2)
        def attempt(key):
            connections.close_all()
            try:
                barrier.wait(timeout=10)
                return str(register(user=AnonymousUser(),program_id=program.pk,answers={'identity':national()},submission_key=key).pk)
            except ValidationError: return 'duplicate'
            finally: connections.close_all()
        with ThreadPoolExecutor(max_workers=2) as pool: results=list(pool.map(attempt,keys))
        self.assertEqual(program.registrations.count(),1)
        if same_key: self.assertEqual(results[0],results[1])
        else: self.assertEqual(results.count('duplicate'),1)

    def test_same_identity_concurrent_requests(self): self.attempt_pair(False)
    def test_same_request_concurrent_retries(self): self.attempt_pair(True)
