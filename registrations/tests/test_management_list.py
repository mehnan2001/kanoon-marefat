from datetime import datetime
from zoneinfo import ZoneInfo
from django.urls import reverse
from core.testing import MediaAPITestCase
from programs.models import Program
from registrations.models import Registration
from payments.models import Payment


class ParticipantManagementTests(MediaAPITestCase):
    def setUp(self):
        super().setUp()
        self.program=Program.objects.create(title='Program',description='Text',capacity=50)
        self.other=Program.objects.create(title='Other',description='Text')
        self.url=reverse('registration-list')
        self.snapshot=[{'key':'given','profile_source':'first_name','label':'نام','kind':'text'},
            {'key':'family','profile_source':'last_name','label':'نام خانوادگی','kind':'text'},
            {'key':'contact','system_role':'registrant_mobile','label':'موبایل','kind':'phone'},
            {'key':'code','system_role':'national_id','label':'کد ملی','kind':'text'}]
        self.row=Registration.objects.create(program=self.program,full_name='HIDDEN-COMPATIBILITY-NAME',phone='09999999999',
            amount=100,status='awaiting_payment',review_state='awaiting_review',registration_group='women',form_snapshot=self.snapshot,
            answers={'given':'آزاده','family':'آزمایشی','contact':'09123456789','code':'0012345678','unbound':'HIDDEN-UNBOUND'})
        Payment.objects.create(registration=self.row,amount=100,status='pending')
        self.as_staff()

    def query(self,**params): return self.client.get(self.url,{'program':self.program.pk,**params})

    def test_only_explicit_snapshot_identities_are_projected(self):
        result=self.query()
        self.assertEqual(result.status_code,200,result.data)
        item=result.data['results'][0]
        self.assertEqual(item['participant_identity'],{'name':'آزاده آزمایشی','mobile':'09123456789','national_id':'0012345678'})
        self.assertEqual(item['payment_state'],'awaiting_receipt')
        self.assertEqual(item['payment_presentation']['label'],'در انتظار پرداخت')
        self.assertEqual(item['payment_presentation']['method'],'پرداخت نشده')
        self.assertEqual(result.data['identity_fields'],['name','mobile','national_id'])
        self.row.form_snapshot=[];self.row.save()
        result=self.query()
        self.assertEqual(result.data['results'][0]['participant_identity'],{'mobile':'09999999999'})
        self.assertEqual(result.data['identity_fields'],['mobile'])

    def test_mobile_formats_partial_digits_and_multiple_shared_contacts(self):
        for value in ['09123456789','989123456789','+989123456789','۰۰۹۸۹۱۲۳۴۵۶۷۸۹','٠٩١٢٣٤٥٦٧٨٩','0912','+98912','912345','0912 345-6789']:
            with self.subTest(value=value):
                result=self.query(search=value)
                self.assertEqual(result.status_code,200,result.data)
                self.assertEqual(result.data['count'],1)
        Registration.objects.create(program=self.program,phone='09123456789',amount=0,status='confirmed')
        Registration.objects.create(program=self.other,phone='09123456789',amount=0,status='confirmed')
        self.assertEqual(self.query(search='989123456789').data['count'],2)
        self.assertEqual(self.query(search='0912',registration_group='women').data['count'],1)

    def test_legacy_mobile_sources_and_stored_formats(self):
        cases=[
            ([],{},'+98 912 345 6789'),
            ([],{'mobile':'۹۸۹۱۲۳۴۵۶۷۸۹'},''),
            ([{'key':'old','kind':'phone'}],{'old':'٠٩١٢ ٣٤٥-٦٧٨٩'},''),
            ([{'key':'old','profile_source':'phone_number'}],{'old':'00989123456789'},''),
            ([{'key':'old','system_role':'registrant_mobile'}],{'old':'+989123456789'},'09350000000'),
        ]
        for snapshot,answers,phone in cases:
            with self.subTest(source=snapshot):
                self.row.form_snapshot=snapshot;self.row.answers=answers;self.row.phone=phone;self.row.save()
                result=self.query(search='09123456789')
                self.assertEqual(result.status_code,200,result.data);self.assertEqual(result.data['count'],1)
                self.assertEqual(result.data['results'][0]['participant_identity']['mobile'],'09123456789')
                self.assertIn('mobile',result.data['identity_fields'])

    def test_mobile_does_not_use_account_profile_or_other_program(self):
        self.row.user=self.user;self.row.save()
        self.user.phone_number='09351112233';self.user.save()
        self.assertEqual(self.query(search='09351112233').data['count'],0)
        self.assertEqual(self.query(search='09999999999').data['count'],0)
        self.assertEqual(self.query(search='0912').data['count'],1)

    def test_mobile_search_paginated_with_filters(self):
        for index in range(22):
            Registration.objects.create(program=self.program,phone='+989123456789',amount=0,status='confirmed',registration_group='women')
        result=self.query(search='98912',registration_group='women',payment_state='free')
        self.assertEqual(result.data['count'],22);self.assertEqual(len(result.data['results']),20)
        second=self.client.get(result.data['next'])
        self.assertEqual(len(second.data['results']),2)
        self.assertIn('search=98912',result.data['next'])

    def test_management_page_size_is_explicit_and_preserves_filters(self):
        for index in range(22):
            Registration.objects.create(program=self.program,amount=0,status='confirmed',registration_group='women')
        result=self.query(registration_group='women',page_size='10')
        self.assertEqual(result.data['count'],23)
        self.assertEqual(len(result.data['results']),10)
        self.assertIn('page_size=10',result.data['next'])
        self.assertIn('registration_group=women',result.data['next'])
        second=self.client.get(result.data['next'])
        self.assertEqual(len(second.data['results']),10)
        last=self.client.get(second.data['next'])
        self.assertEqual(len(last.data['results']),3)
        self.assertIsNone(last.data['next'])

    def test_search_uses_tracking_and_declared_identity_not_compatibility_columns(self):
        for search in [self.row.tracking_code,'آزاده آزمایشی','09123456789','+98 9123456789','۰۰۱۲۳۴۵۶۷۸']:
            with self.subTest(search=search):
                result=self.query(search=search)
                self.assertEqual(result.status_code,200,result.data)
                self.assertEqual(result.data['count'],1)
        for search in ['HIDDEN-COMPATIBILITY-NAME','09999999999','HIDDEN-UNBOUND']:
            self.assertEqual(self.query(search=search).data['count'],0)

    def test_combined_group_review_payment_date_search_filters(self):
        Registration.objects.filter(pk=self.row.pk).update(created_at=datetime(2026,11,8,0,10,tzinfo=ZoneInfo('Asia/Tehran')))
        filters={'registration_group':'women','review_state':'awaiting_review','payment_state':'awaiting_receipt',
            'date_from':'2026-11-08','date_to':'2026-11-08','search':'آزاده'}
        result=self.query(**filters)
        self.assertEqual(result.status_code,200,result.data);self.assertEqual(result.data['count'],1)
        for key,value in [('registration_group','men'),('payment_state','approved'),('date_to','2026-11-07')]:
            invalid={**filters,key:value}
            result=self.query(**invalid)
            self.assertIn(result.status_code,[200,400])
            if result.status_code==200:self.assertEqual(result.data['count'],0)
        self.assertEqual(self.query(date_from='2026-11-09',date_to='2026-11-10').data['count'],0)

    def test_payment_state_uses_effective_history_without_duplicate_rows(self):
        Payment.objects.create(registration=self.row,amount=100,status='rejected')
        self.assertEqual(self.query(payment_state='awaiting_receipt').data['count'],1)
        Payment.objects.create(registration=self.row,amount=100,status='approved')
        result=self.query(payment_state='approved')
        self.assertEqual(result.data['count'],1)
        self.assertEqual(result.data['results'][0]['payment_state'],'approved')
        self.assertEqual(self.query(payment_state='rejected').data['count'],0)

    def test_free_and_legacy_confirmed_summary(self):
        Registration.objects.create(program=self.program,amount=0,status='confirmed',review_state='')
        Registration.objects.create(program=self.program,amount=100,status='awaiting_payment',review_state='needs_correction')
        Registration.objects.create(program=self.other,amount=0,status='confirmed')
        result=self.query(search='no-match')
        self.assertEqual(result.data['count'],0)
        summary=result.data['summary']
        self.assertEqual({key:summary[key] for key in ['total','approved','awaiting_review','needs_correction','awaiting_payment']},{'total':3,'approved':1,'awaiting_review':1,'needs_correction':1,'awaiting_payment':1})
        self.assertEqual({key:summary[key] for key in ['initial','receipt_review','closed']},{'initial':0,'receipt_review':0,'closed':0})
        self.assertEqual(self.query(review_state='approved',payment_state='free').data['count'],1)

    def test_pagination_keeps_all_parameters_and_stable_identity_columns(self):
        for index in range(24):
            Registration.objects.create(program=self.program,amount=0,status='confirmed',registration_group='women')
        response=self.query(registration_group='women')
        self.assertEqual(response.data['count'],25);self.assertEqual(len(response.data['results']),20)
        self.assertIn('registration_group=women',response.data['next'])
        self.assertIn('program=',response.data['next'])
        second=self.client.get(response.data['next'])
        self.assertEqual(len(second.data['results']),5)
        self.assertEqual(second.data['identity_fields'],response.data['identity_fields'])
        self.assertFalse({row['id'] for row in response.data['results']} & {row['id'] for row in second.data['results']})

    def test_invalid_filters_are_rejected(self):
        for params in [{'payment_state':'wrong'},{'registration_group':'wrong'},{'date_from':'invalid'},{'date_from':'2026-11-09','date_to':'2026-11-01'},{'program':'wrong'}]:
            with self.subTest(params=params):self.assertEqual(self.query(**params).status_code,400)

    def test_staff_only_summary_and_identity_owner_needs_otp_for_private_detail(self):
        self.row.user=self.user;self.row.save()
        self.as_guest();self.assertEqual(self.query().status_code,401)
        self.as_user();response=self.query()
        self.assertEqual(response.data['count'],1)
        self.assertNotIn('summary',response.data);self.assertNotIn('identity_fields',response.data)
        self.assertNotIn('participant_identity',response.data['results'][0]);self.assertNotIn('answers',response.data['results'][0])
        self.assertEqual(self.client.get(reverse('registration-detail',args=[self.row.pk])).status_code,403)
        self.as_staff();detail=self.client.get(reverse('registration-detail',args=[self.row.pk]))
        self.assertEqual(detail.status_code,200);self.assertEqual(detail.data['answers'],self.row.answers)
        self.assertEqual(detail.data['form_snapshot'],self.snapshot)

    def test_changed_current_form_does_not_change_historical_identity(self):
        from programs.models import FormField
        FormField.objects.create(program=self.program,key='new_mobile',label='New',kind='phone',system_role='registrant_mobile')
        self.assertEqual(self.query(search='09123456789').data['count'],1)
        self.row.refresh_from_db();self.assertEqual(self.row.form_snapshot,self.snapshot)
