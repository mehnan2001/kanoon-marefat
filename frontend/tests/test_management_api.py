from datetime import timedelta

from django.urls import reverse
from django.utils import timezone

from core.testing import MediaAPITestCase, image_upload
from news.models import Article
from payments.models import Payment
from programs.models import Program
from registrations.models import Registration


class ManagementAPITests(MediaAPITestCase):
    def setUp(self):
        super().setUp()
        self.program=Program.objects.create(title='Camp',description='Text',status='published',registration_open=True,price=200)
        self.registration=Registration.objects.create(program=self.program,user=self.user,full_name='Student',phone='09123456789',amount=200,status='awaiting_payment')
        self.payment=Payment.objects.create(registration=self.registration,amount=200,receipt=image_upload())

    def test_overview_requires_staff_and_returns_real_counts(self):
        url=reverse('management-overview')
        self.assertEqual(self.client.get(url).status_code,401)
        self.as_user()
        self.assertEqual(self.client.get(url).status_code,403)
        Article.objects.create(title='News',body='Body',status='published')
        Article.objects.create(title='Draft',body='Body')
        Article.objects.create(title='Future',body='Body',status='published',published_at=timezone.now()+timedelta(days=1))
        self.as_staff()
        response=self.client.get(url)
        self.assertEqual(response.status_code,200,response.data)
        self.assertEqual(response['Cache-Control'],'private, no-store')
        self.assertEqual(response.data['counts']['news'],3)
        self.assertEqual(response.data['counts']['published_news'],1)
        self.assertEqual(response.data['counts']['programs'],1)
        self.assertEqual(response.data['counts']['registrations'],1)
        self.assertEqual(response.data['counts']['pending_payments'],1)
        self.assertEqual(response.data['counts']['approved_amount'],'0')
        self.assertEqual(sum(day['count'] for day in response.data['registration_days']),1)
        self.assertEqual(len(response.data['registration_days']),7)
        self.assertEqual(response.data['pending_payments'][0]['full_name'],'Student')

    def test_staff_filters_and_search_do_not_expand_user_scope(self):
        self.as_staff()
        self.assertEqual(self.client.get(reverse('registration-list')+'?status=confirmed').data['count'],0)
        self.assertEqual(self.client.get(reverse('registration-list')+f'?search={self.registration.tracking_code}').data['count'],1)
        self.assertEqual(self.client.get(reverse('registration-list')+'?program=invalid').status_code,400)
        self.assertEqual(self.client.get(reverse('payment-list')+'?status=pending&search=Student').data['count'],1)
        self.assertEqual(self.client.get(reverse('payment-list')+'?status=approved').data['count'],0)
        other=type(self.user).objects.create_user(username='other')
        self.client.force_authenticate(other)
        self.assertEqual(self.client.get(reverse('registration-list')+'?search=Student').data['count'],0)
        self.assertEqual(self.client.get(reverse('payment-list')+'?status=pending').data['count'],0)

    def test_registration_program_dashboard_is_staff_only_and_program_scoped(self):
        url=reverse('management-registration-programs')
        self.assertEqual(self.client.get(url).status_code,401)
        self.as_staff()
        response=self.client.get(url)
        self.assertEqual(response.status_code,200,response.data)
        self.assertEqual(response.data['count'],1)
        card=response.data['results'][0]
        self.assertEqual(card['program']['id'],self.program.pk)
        self.assertEqual(card['stats']['total'],1)
        self.assertEqual(card['stats']['receipt_review'],1)
        self.assertEqual(card['stats']['awaiting_payment'],0)
        self.assertEqual(card['stats']['action_required'],1)
        self.assertEqual(self.client.get(url+'?search=not-found').data['count'],0)
        scoped=self.client.get(reverse('registration-list')+f'?program={self.program.pk}&stat=receipt_review')
        self.assertEqual(scoped.status_code,200,scoped.data)
        self.assertEqual(scoped.data['count'],1)
        self.assertEqual(scoped.data['summary']['receipt_review'],1)

    def test_optional_images_can_be_removed_and_new_files_are_validated(self):
        self.as_staff()
        article=Article.objects.create(title='News',body='Body',cover=image_upload('cover.png'))
        response=self.client.patch(reverse('news-detail',args=[article.pk]),{'cover':None})
        self.assertEqual(response.status_code,200,response.data)
        article.refresh_from_db()
        self.assertFalse(article.cover)
        self.program.poster=image_upload('poster.png')
        self.program.save()
        response=self.client.patch(reverse('program-detail',args=[self.program.pk]),{'poster':None})
        self.assertEqual(response.status_code,200,response.data)
        self.program.refresh_from_db()
        self.assertFalse(self.program.poster)

    def test_management_shell_is_private_and_old_admin_is_still_available(self):
        response=self.client.get('/admin/')
        self.assertEqual(response.status_code,200)
        self.assertContains(response,'management/app.js')
        self.assertIn('no-store',response['Cache-Control'])
        self.assertIn('csrftoken',response.cookies)
        self.assertEqual(self.client.get('/django-admin/login/').status_code,200)
