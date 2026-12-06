from copy import deepcopy
from datetime import datetime
from zoneinfo import ZoneInfo

from django.urls import reverse
from rest_framework.test import APIClient

from core.testing import MediaAPITestCase, image_upload
from programs.models import Program, FormField
from programs.serializers import FormFieldSerializer
from registrations.models import Registration
from registrations.tests.access import access_headers
from payments.models import PaymentConfiguration, Payment


class RegistrationReviewTests(MediaAPITestCase):
    def setUp(self):
        super().setUp()
        self.program=Program.objects.create(title='Review',description='Test',status='published',registration_open=True,
            login_required=False,starts_at=datetime(2030,6,15,10,tzinfo=ZoneInfo('Asia/Tehran')))
        self.birth=FormField.objects.create(program=self.program,key='dob',kind='date',label='Birth',system_role='birth_date')
        FormField.objects.create(program=self.program,key='note',kind='text',label='Note',required=False)
        PaymentConfiguration.objects.create(card_enabled=True,card_number='6037991234567890',card_holder='Test')

    def make(self,**extra):
        self.as_guest()
        response=self.client.post(reverse('registration-list'),{'program':self.program.pk,
            'answers':{'dob':'2015-06-15','note':'Original'},**extra})
        self.assertEqual(response.status_code,201,response.data)
        self.id=response.data['id']
        self.row=Registration.objects.get(pk=self.id)
        if not self.row.phone:
            self.row.phone="09123456789"; self.row.save(update_fields=["phone"])
        self.access=access_headers(self.row) if self.row.phone.startswith("09") else {}
        return self.row

    def decision(self,action='correct',**extra):
        self.as_staff()
        return self.client.post(reverse('registration-decision',args=[self.id]),
            {'action':action,'reason':'wrong_information','public_message':'پیام قابل نمایش','internal_note':'PRIVATE-NOTE',**extra})

    def correction(self,**data):
        self.as_guest()
        return self.client.post(reverse('registration-correction',args=[self.id]),data,format='multipart' if 'receipt' in data else 'json',**self.access)

    def test_exact_age_at_start_and_persian_conversion(self):
        self.program.min_age=15; self.program.max_age=16; self.program.save()
        self.make(answers={'dob':'۱۳۹۴/۰۳/۲۵'})
        self.assertEqual(self.row.answers['dob'],'2015-06-15')
        self.assertEqual(self.row.eligibility_snapshot['min_age'],15)
        invalid=self.client.post(reverse('registration-list'),{'program':self.program.pk,'answers':{'dob':'2015-06-16'}})
        self.assertEqual(invalid.status_code,400)
        self.assertIn('dob',invalid.data['answers'])

    def test_invalid_future_and_missing_birth_dates(self):
        for value in ['2015-02-30','۱۴۰۰/۱۲/۳۰','2099-01-01','bad',True]:
            with self.subTest(value=value):
                result=self.client.post(reverse('registration-list'),{'program':self.program.pk,'answers':{'dob':value}})
                self.assertEqual(result.status_code,400)
        self.program.min_age=15; self.program.save()
        self.birth.required=False; self.birth.save()
        self.assertEqual(self.client.post(reverse('registration-list'),{'program':self.program.pk,'answers':{}}).status_code,400)

    def test_activation_requires_exactly_one_birth_field_and_start(self):
        program=Program.objects.create(title='Draft',description='Text',min_age=10,registration_open=False)
        self.as_staff(); url=reverse('program-detail',args=[program.pk])
        self.assertEqual(self.client.patch(url,{'status':'published'}).status_code,400)
        self.assertEqual(self.client.patch(url,{'starts_at':self.program.starts_at.isoformat(),'registration_open':True}).status_code,400)
        field=FormField.objects.create(program=program,key='birth',label='Birth',kind='date',system_role='birth_date')
        self.assertEqual(self.client.patch(url,{'starts_at':self.program.starts_at.isoformat(),'status':'published'}).status_code,200)
        result=self.client.put(reverse('program-form-fields',args=[program.pk]),{'fields':[],'deleted_ids':[field.pk]})
        self.assertEqual(result.status_code,400)
        self.assertTrue(FormField.objects.filter(pk=field.pk).exists())
        second=FormFieldSerializer(field).data
        result=self.client.put(reverse('program-form-fields',args=[program.pk]),{'fields':[second,
            {'key':'duplicate','label':'Duplicate','kind':'date','system_role':'birth_date'}]})
        self.assertEqual(result.status_code,400)

    def segmented(self):
        self.program.capacity_mode='segmented'; self.program.women_enabled=True; self.program.men_enabled=True
        self.program.women_capacity=2; self.program.men_capacity=1
        self.program.women_min_age=15; self.program.women_max_age=16
        self.program.men_min_age=17; self.program.men_max_age=18; self.program.save()

    def test_gender_age_limits_and_step_api(self):
        self.segmented()
        self.make(registration_group='women')
        result=self.client.post(reverse('program-validate-age',args=[self.program.pk]),{'birth_date':'2015-06-15','registration_group':'men'})
        self.assertEqual(result.status_code,400)
        self.assertEqual(self.client.post(reverse('program-validate-age',args=[self.program.pk]),{'birth_date':'2013-06-15','registration_group':'men'}).status_code,200)
        self.assertEqual(self.client.post(reverse('registration-list'),{'program':self.program.pk,'registration_group':'men','answers':{'dob':'2015-06-15'}}).status_code,400)

    def test_group_correction_rechecks_age_and_capacity(self):
        self.segmented(); self.make(registration_group='women')
        self.assertEqual(self.decision(scopes=['group']).status_code,200)
        self.assertEqual(self.correction(registration_group='men').status_code,400)
        self.row.refresh_from_db(); self.assertEqual(self.row.registration_group,'women')
        self.program.men_min_age=15; self.program.men_max_age=16; self.program.save()
        Registration.objects.create(program=self.program,registration_group='men',amount=0,status='confirmed')
        self.assertEqual(self.correction(registration_group='men').status_code,400)
        Registration.objects.filter(registration_group='men').update(status='cancelled')
        self.assertEqual(self.correction(registration_group='men').status_code,200)
        self.row.refresh_from_db(); self.assertEqual(self.row.registration_group,'men')
        self.assertEqual(self.row.review_state,'awaiting_review')

    def test_answers_use_frozen_snapshot_and_audit_original_values(self):
        self.make(); snapshot=deepcopy(self.row.form_snapshot)
        self.assertEqual(self.decision(scopes=['answers']).status_code,200)
        FormField.objects.filter(pk=self.birth.pk).update(label='Changed',validation={'min_date':'2020-01-01'})
        result=self.correction(answers={'dob':'2015-06-15','note':'Corrected'})
        self.assertEqual(result.status_code,200,result.data)
        self.row.refresh_from_db()
        self.assertEqual(self.row.form_snapshot,snapshot)
        self.assertEqual(self.row.answers['note'],'Corrected')
        self.assertEqual(self.row.review_history[-1]['before']['answers']['note'],'Original')
        self.assertEqual(self.correction(answers={'dob':'2015-06-15'}).status_code,400)

    def test_paid_receipt_correction_retains_old_payment(self):
        self.program.price=100; self.program.save(); self.make()
        payment=self.client.post(reverse('payment-card-receipts'),{'registration':self.id,'receipt':image_upload()},format='multipart',**self.access)
        self.assertEqual(payment.status_code,201,payment.data)
        self.assertEqual(self.decision(scopes=['receipt'],reason='invalid_receipt').status_code,200)
        self.assertEqual(self.correction().status_code,400)
        result=self.correction(receipt=image_upload('corrected.png'))
        self.assertEqual(result.status_code,200,result.data)
        self.assertEqual(Payment.objects.filter(registration_id=self.id).count(),2)
        self.assertEqual(self.correction(receipt=image_upload('replay.png')).status_code,400)
        self.assertEqual(Payment.objects.filter(registration_id=self.id).count(),2)
        self.assertEqual(Payment.objects.get(pk=payment.data['id']).status,'rejected')
        self.assertEqual(self.decision('approve').status_code,200)
        self.row.refresh_from_db(); self.assertEqual(self.row.status,'confirmed')
        self.assertEqual(Payment.objects.filter(status='approved').count(),1)

    def test_two_step_initial_review_cannot_request_information_correction(self):
        self.program.price=100; self.program.requires_initial_approval=True; self.program.save()
        self.make()
        self.assertEqual(self.row.review_state,'awaiting_initial_approval')
        self.assertEqual(self.decision(scopes=['answers']).status_code,400)

    def test_two_step_initial_approval_starts_payment_without_finalizing(self):
        self.program.price=100; self.program.requires_initial_approval=True; self.program.save()
        self.make()
        response=self.decision('approve')
        self.assertEqual(response.status_code,200,response.data)
        self.row.refresh_from_db()
        self.assertEqual(self.row.review_state,'awaiting_receipt')
        self.assertEqual(self.row.status,'awaiting_payment')
        self.assertIsNotNone(self.row.payment_deadline)

    def test_two_step_receipt_correction_preserves_initial_approval(self):
        self.program.price=100; self.program.requires_initial_approval=True; self.program.save()
        self.make()
        self.assertEqual(self.decision('approve').status_code,200)
        self.row.refresh_from_db(); initial_approved_at=self.row.initial_approved_at
        payment=self.client.post(reverse('payment-card-receipts'),{'registration':self.id,'receipt':image_upload()},format='multipart',**self.access)
        self.assertEqual(payment.status_code,201,payment.data)
        self.assertEqual(self.client.post(reverse('payment-review',args=[payment.data['id']]),{'approve':False,'note':'Unreadable'}).status_code,200)
        self.row.refresh_from_db(); self.assertEqual(self.row.correction_scopes,['receipt'])
        self.assertEqual(self.correction(receipt=image_upload('corrected-two-step.png')).status_code,200)
        self.row.refresh_from_db()
        self.assertEqual(self.row.initial_approved_at,initial_approved_at)
        self.assertEqual(self.row.review_state,'awaiting_review')

    def test_reason_is_required_and_internal_note_is_private(self):
        self.make()
        self.assertEqual(self.decision(reason='',scopes=['answers']).status_code,400)
        self.assertEqual(self.decision(scopes=['answers']).status_code,200)
        self.as_guest()
        result=self.client.get(reverse('registration-detail',args=[self.id]),**self.access)
        self.assertNotIn('PRIVATE-NOTE',str(result.data))
        self.assertIn('پیام قابل نمایش',result.data['public_message'])
        self.assertEqual(result['Cache-Control'],'private, no-store')
        self.assertEqual(result['Referrer-Policy'],'no-referrer')

    def test_final_rejection_and_free_cancellation_are_idempotent(self):
        self.make(); snapshot=deepcopy(self.row.form_snapshot)
        self.assertEqual(self.row.status,'confirmed')
        self.assertEqual(self.decision('reject').status_code,200)
        self.row.refresh_from_db(); history=deepcopy(self.row.review_history)
        self.assertEqual(self.decision('reject').status_code,200)
        self.row.refresh_from_db()
        self.assertEqual(self.row.review_history,history)
        self.assertEqual(self.row.status,'cancelled'); self.assertEqual(self.row.review_state,'rejected')
        self.assertEqual(self.row.form_snapshot,snapshot)
        self.assertEqual(self.decision('approve').status_code,400)
        self.make()
        self.assertEqual(self.decision('cancel').status_code,200)
        self.row.refresh_from_db(); self.assertEqual(self.row.status,'cancelled')

    def test_unauthorized_correction_receipt_and_csrf(self):
        self.make(); self.decision(scopes=['answers'])
        other=APIClient()
        self.assertEqual(other.post(reverse('registration-correction',args=[self.id]),{'answers':{}}).status_code,401)
        self.assertEqual(self.correction(receipt=image_upload()).status_code,400)
        strict=APIClient(enforce_csrf_checks=True)
        self.assertEqual(strict.post(reverse('registration-correction',args=[self.id]),{'answers':{}},**self.access).status_code,403)
        self.as_user()
        self.assertEqual(self.client.get(reverse('registration-detail',args=[self.id])).status_code,403)

    def test_legacy_endpoints_removed_and_token_header_never_grants_access(self):
        self.make()
        self.assertEqual(self.client.post('/api/v1/registrations/track/',{'tracking_token':'x'*43}).status_code,404)
        self.assertEqual(self.client.post(f'/api/v1/registrations/{self.id}/tracking-link/',{}).status_code,404)
        self.assertEqual(self.client.get(reverse('registration-detail',args=[self.id]),HTTP_X_REGISTRATION_TOKEN='x'*43).status_code,401)

    def test_existing_file_is_retained_during_answer_correction(self):
        from registrations.models import Attachment
        self.make()
        item={'key':'document','label':'Document','kind':'file','required':True,'choices':[],'validation':{},'profile_source':''}
        self.row.form_snapshot.append(item); self.row.answers['document']='original.png'
        self.row.save()
        attachment=Attachment.objects.create(registration=self.row,field_key='document',original_name='original.png',file=image_upload('original.png'))
        snapshot=deepcopy(self.row.form_snapshot)
        self.decision(scopes=['answers'])
        result=self.correction(answers={'dob':'2015-06-15','note':'Updated'})
        self.assertEqual(result.status_code,200,result.data)
        self.row.refresh_from_db()
        self.assertEqual(self.row.answers['document'],'original.png')
        self.assertEqual(self.row.form_snapshot,snapshot)
        self.assertTrue(attachment.file.storage.exists(attachment.file.name))

    def test_final_rejection_releases_capacity_and_preserves_approved_payment(self):
        self.program.price=100; self.program.capacity=1; self.program.save()
        self.make()
        Payment.objects.create(registration=self.row,amount=100,status='approved')
        self.row.status='confirmed'; self.row.save()
        self.assertEqual(self.decision('reject',reason='ineligible').status_code,200)
        self.assertEqual(Payment.objects.get().status,'approved')
        self.assertEqual(self.client.get(reverse('program-detail',args=[self.program.pk])).data['remaining_capacity'],1)
        self.assertEqual(self.decision('reject',reason='ineligible').status_code,200)
        self.assertEqual(self.client.get(reverse('program-detail',args=[self.program.pk])).data['remaining_capacity'],1)

    def test_tracking_html_is_private_and_uses_no_referrer(self):
        self.make()
        for url in ['/track/',f'/registrations/{self.id}/']:
            response=self.client.get(url)
            self.assertEqual(response.status_code,200)
            self.assertEqual(response['Cache-Control'],'private, no-store')
            self.assertEqual(response['Referrer-Policy'],'no-referrer')

    def test_legacy_identity_correction_and_new_snapshot_identity(self):
        self.program.legacy_identity_fields=True; self.program.save()
        self.make(full_name='Old Name',phone='00000000000')
        self.row.phone="09123456789"; self.row.save(); self.access=access_headers(self.row); self.decision(scopes=['answers'])
        self.as_user()
        response=self.client.post(reverse('registration-correction',args=[self.id]),dict(full_name='Corrected Name',phone='00000000001',answers={'dob':'2015-06-15'}),**self.access)
        self.assertEqual(response.status_code,200,response.data)
        self.row.refresh_from_db(); self.assertEqual(self.row.full_name,'Corrected Name')

    def test_private_tracking_rate_limit(self):
        self.make()
        for _ in range(20):
            self.assertEqual(self.client.get(reverse('registration-detail',args=[self.id])).status_code,401)
        self.assertEqual(self.client.get(reverse('registration-detail',args=[self.id])).status_code,429)

    def test_unrequested_payload_and_missing_cancel_reason_rejected(self):
        self.make(); self.decision(scopes=['answers'])
        self.assertEqual(self.correction(user=self.user.pk,answers={'dob':'2015-06-15'}).status_code,400)
        self.as_staff()
        self.assertEqual(self.client.post(reverse('registration-cancel',args=[self.id])).status_code,400)

    def test_signed_in_age_uses_answer_without_changing_profile(self):
        self.program.min_age=15; self.program.max_age=16; self.program.save()
        self.user.age=99; self.user.save()
        self.as_user()
        response=self.client.post(reverse('registration-list'),{'program':self.program.pk,'answers':{'dob':'2015-06-15'}})
        self.assertEqual(response.status_code,201,response.data)
        self.assertEqual(Registration.objects.get().user_id,self.user.pk)
        self.user.refresh_from_db(); self.assertEqual(self.user.age,99)

    def test_unrestricted_group_does_not_require_optional_birth_answer(self):
        self.segmented()
        self.program.men_min_age=None; self.program.men_max_age=None; self.program.save()
        self.birth.required=False; self.birth.save()
        response=self.client.post(reverse('registration-list'),{'program':self.program.pk,'registration_group':'men','answers':{}})
        self.assertEqual(response.status_code,201,response.data)

    def test_legacy_receipt_only_correction_does_not_require_new_birth_field(self):
        self.program.min_age=15; self.program.price=100; self.program.save()
        self.row=Registration.objects.create(program=self.program,amount=100,status='awaiting_payment')
        self.id=str(self.row.pk); self.row.phone="09123456789"; self.row.save(); self.access=access_headers(self.row)
        Payment.objects.create(registration=self.row,amount=100,receipt=image_upload())
        self.assertEqual(self.decision(scopes=['receipt'],reason='invalid_receipt').status_code,200)
        response=self.correction(receipt=image_upload('corrected.png'))
        self.assertEqual(response.status_code,200,response.data)
        self.row.refresh_from_db(); self.assertEqual(self.row.form_snapshot,[])
