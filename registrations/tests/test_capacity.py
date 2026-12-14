from concurrent.futures import ThreadPoolExecutor
import io
from datetime import timedelta
from threading import Barrier

from django.contrib.auth.models import AnonymousUser
from django.db import connection, connections
from django.test import TransactionTestCase
from django.core import management
from django.utils import timezone
from django.urls import reverse
from rest_framework.exceptions import ValidationError

from core.testing import MediaAPITestCase
from programs.models import Program, FormField
from registrations.models import Registration
from registrations.services import register
from payments.models import Payment


class CapacityTests(MediaAPITestCase):
    def setUp(self):
        super().setUp()
        self.program=Program.objects.create(title='Capacity',description='Text',status='published',registration_open=True,login_required=False)
        self.url=reverse('registration-list')

    def submit(self,group=None):
        return self.client.post(self.url,{'program':self.program.pk,'answers':{},**({'registration_group':group} if group is not None else {})})

    def segmented(self,**kwargs):
        for key,value in dict(capacity_mode='segmented',women_enabled=True,men_enabled=True,women_capacity=1,men_capacity=2,**kwargs).items():
            setattr(self.program,key,value)
        self.program.save()

    def test_informational_program_rejects_registration(self):
        self.program.registration_enabled=False; self.program.save()
        self.assertEqual(self.submit().status_code,400)
        data=self.client.get(reverse('program-detail',args=[self.program.pk])).data
        self.assertEqual(data['registration_state'],'informational')
        self.assertIsNone(data['remaining_capacity'])
        self.assertEqual(data['group_capacities'],{})
        self.assertEqual(self.client.get(reverse('program-list'),{'registration':'informational'}).data['count'],1)

    def test_shared_capacity_counts_pending_and_releases_cancelled(self):
        self.program.capacity=1; self.program.price=100; self.program.save()
        self.assertEqual(self.submit('women').status_code,201)
        row=Registration.objects.get()
        self.assertEqual(row.registration_group,'')
        self.assertEqual(row.status,'awaiting_payment')
        self.assertEqual(self.submit().status_code,400)
        row.status='cancelled'; row.save()
        self.assertEqual(self.submit().status_code,201)

    def test_expired_unpaid_bale_releases_exactly_one_capacity_slot(self):
        self.program.capacity=2; self.program.price=100; self.program.save()
        self.assertEqual(self.submit().status_code,201)
        first=Registration.objects.order_by('created_at').first()
        self.assertEqual(self.submit().status_code,201)
        self.assertEqual(self.client.get(reverse('program-detail',args=[self.program.pk])).data['remaining_capacity'],0)
        Payment.objects.create(registration=first,amount=100,method=Payment.Method.BALE,
                               status=Payment.Status.PENDING,expires_at=timezone.now()+timedelta(minutes=10))
        first.payment_deadline=timezone.now()-timedelta(seconds=1); first.save(update_fields=['payment_deadline'])
        management.call_command('expire_pending_registrations', verbosity=0, stdout=io.StringIO())
        first.refresh_from_db()
        self.assertEqual(first.review_state,'expired_payment')
        self.assertEqual(self.client.get(reverse('program-detail',args=[self.program.pk])).data['remaining_capacity'],1)
        management.call_command('expire_pending_registrations', verbosity=0, stdout=io.StringIO())
        self.assertEqual(self.client.get(reverse('program-detail',args=[self.program.pk])).data['remaining_capacity'],1)
        self.assertEqual(self.submit().status_code,201)
        self.assertEqual(self.client.get(reverse('program-detail',args=[self.program.pk])).data['remaining_capacity'],0)
        self.assertEqual(self.submit().status_code,400)

    def test_two_groups_independent_and_server_validated(self):
        self.segmented()
        self.assertEqual(self.submit().status_code,400)
        self.assertEqual(self.submit('women').status_code,201)
        self.assertEqual(self.submit('women').status_code,400)
        self.assertEqual(self.submit('men').status_code,201)
        data=self.client.get(reverse('program-detail',args=[self.program.pk])).data
        self.assertEqual(data['registration_state'],'open')
        self.assertEqual(data['group_capacities']['women']['remaining'],0)
        self.assertEqual(self.submit('men').status_code,201)
        self.assertEqual(self.submit('men').status_code,400)
        self.assertEqual(self.client.get(reverse('program-detail',args=[self.program.pk])).data['registration_state'],'full')

    def test_custom_gender_question_does_not_control_capacity(self):
        self.segmented()
        FormField.objects.create(program=self.program,key='gender',label='Gender',kind='select',choices=['women','men'])
        response=self.client.post(self.url,{'program':self.program.pk,'registration_group':'women','answers':{'gender':'men'}})
        self.assertEqual(response.status_code,201,response.data)
        row=Registration.objects.get()
        self.assertEqual(row.registration_group,'women')
        self.assertEqual(row.answers['gender'],'men')

    def test_cancelled_legacy_registration_does_not_block_conversion(self):
        Registration.objects.create(program=self.program,full_name='Legacy',phone='',amount=0,status='cancelled')
        self.as_staff()
        response=self.client.patch(reverse('program-detail',args=[self.program.pk]),
            {'capacity_mode':'segmented','women_enabled':True,'women_capacity':1})
        self.assertEqual(response.status_code,200,response.data)
        self.assertEqual(Registration.objects.get().registration_group,'')

    def test_single_group_is_automatic_and_disabled_group_rejected(self):
        for enabled in ['women','men']:
            with self.subTest(group=enabled):
                Registration.objects.all().delete()  # Isolated test fixtures only.
                self.program.capacity_mode='segmented'
                self.program.women_enabled=enabled=='women'; self.program.men_enabled=enabled=='men'
                self.program.women_capacity=1; self.program.men_capacity=1; self.program.save()
                self.assertEqual(self.submit('men' if enabled=='women' else 'women').status_code,400)
                self.assertEqual(self.submit().status_code,201)
                self.assertEqual(Registration.objects.get().registration_group,enabled)

    def test_signed_in_and_closed_form(self):
        self.segmented()
        self.as_user()
        self.assertEqual(self.submit('women').status_code,201)
        self.assertEqual(Registration.objects.get().user_id,self.user.pk)
        self.program.registration_open=False; self.program.save()
        self.as_guest()
        self.assertEqual(self.submit('men').status_code,400)

    def test_unsafe_configuration_changes_rejected_without_mutating_history(self):
        self.submit()
        previous=Registration.objects.values().get()
        self.as_staff()
        url=reverse('program-detail',args=[self.program.pk])
        self.assertEqual(self.client.patch(url,{'capacity_mode':'segmented','women_enabled':True,'women_capacity':2}).status_code,400)
        self.assertEqual(Registration.objects.values().get(),previous)
        self.program.refresh_from_db(); self.assertEqual(self.program.capacity_mode,'shared')
        self.assertEqual(self.client.patch(url,{'capacity':0}).status_code,400)

    def test_configuration_reduction_and_group_disabling_rejected(self):
        self.segmented(); self.submit('men')
        self.as_staff()
        url=reverse('program-detail',args=[self.program.pk])
        for data in [{'men_capacity':0},{'men_enabled':False},{'men_enabled':False,'women_enabled':False}]:
            self.assertEqual(self.client.patch(url,data).status_code,400)
        self.program.refresh_from_db(); self.assertEqual(self.program.men_capacity,2)

    def test_staff_group_filter_and_regular_user_cannot_change_settings(self):
        self.segmented(); self.submit('women'); self.submit('men')
        self.as_user()
        self.assertEqual(self.client.patch(reverse('program-detail',args=[self.program.pk]),{'women_capacity':100}).status_code,403)
        self.as_staff()
        result=self.client.get(self.url,{'registration_group':'women'})
        self.assertEqual(result.data['count'],1)
        self.assertEqual(result.data['results'][0]['registration_group'],'women')
        self.assertEqual(self.client.get(self.url,{'registration_group':'other'}).status_code,400)

    def test_annotated_catalog_status_matches_group_capacity(self):
        self.segmented(); self.submit('women')
        result=self.client.get(reverse('program-list'),{'registration':'open'})
        self.assertEqual(result.data['count'],1)
        self.submit('men'); self.submit('men')
        self.assertEqual(self.client.get(reverse('program-list'),{'registration':'full'}).data['count'],1)


class ConcurrentCapacityTests(TransactionTestCase):
    def test_two_group_corrections_cannot_take_same_last_place(self):
        if connection.vendor=='sqlite' and 'memory' in str(connection.settings_dict['NAME']):
            self.skipTest('Use RUN_BROWSER_TESTS=1 for file-backed SQLite concurrency tests.')
        from registrations.review import correct
        program=Program.objects.create(title='Transfer',description='Text',status='published',registration_open=True,
            login_required=False,capacity_mode='segmented',women_enabled=True,men_enabled=True,women_capacity=2,men_capacity=1)
        rows=[Registration.objects.create(program=program,registration_group='women',amount=0,status='confirmed',
            review_state='needs_correction',correction_scopes=['group']) for _ in range(2)]
        barrier=Barrier(2)
        def transfer(pk):
            connections.close_all()
            try:
                barrier.wait(timeout=10)
                correct(registration_id=pk,actor=AnonymousUser(),registration_group='men')
                return 'moved'
            except ValidationError: return 'full'
            finally: connections.close_all()
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes=list(pool.map(transfer,[row.pk for row in rows]))
        self.assertCountEqual(outcomes,['moved','full'])
        self.assertEqual(program.registrations.filter(registration_group='men').count(),1)
        self.assertEqual(program.registrations.filter(registration_group='women').count(),1)

    def test_last_place_is_only_allocated_once(self):
        if connection.vendor=='sqlite' and 'memory' in str(connection.settings_dict['NAME']):
            self.skipTest('Use RUN_BROWSER_TESTS=1 for file-backed SQLite concurrency tests.')
        for mode in ['shared','segmented']:
            with self.subTest(mode=mode):
                program=Program.objects.create(title='Concurrent',description='Text',status='published',registration_open=True,
                    login_required=False,capacity=1,capacity_mode=mode,women_enabled=True,women_capacity=1)
                barrier=Barrier(2)
                def attempt():
                    connections.close_all()
                    try:
                        barrier.wait(timeout=10)
                        register(user=AnonymousUser(),program_id=program.pk)
                        return 'created'
                    except ValidationError:
                        return 'full'
                    finally:
                        connections.close_all()
                with ThreadPoolExecutor(max_workers=2) as pool:
                    outcomes=list(pool.map(lambda _:attempt(),range(2)))
                self.assertCountEqual(outcomes,['created','full'])
                self.assertEqual(program.registrations.count(),1)
