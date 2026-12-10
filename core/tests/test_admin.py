from django.contrib.auth import get_user_model
from django.urls import reverse

from core.testing import MediaAPITestCase, image_upload
from news.models import Article
from programs.models import Program
from registrations.models import Registration, Attachment
from payments.models import Payment, PaymentConfiguration


class AdminTests(MediaAPITestCase):
    def setUp(self):
        super().setUp()
        manager = get_user_model().objects.create_superuser(username='admin', email='admin@example.com', password='Admin-Strong-2749!')
        self.client.force_login(manager)

    def test_admin_lists_and_change_forms_render_with_private_files(self):
        article = Article.objects.create(title='News', body='Text')
        program = Program.objects.create(title='Class', description='Text')
        registration = Registration.objects.create(program=program, full_name='Guest', phone='09123456789', amount=100, status='awaiting_payment')
        Attachment.objects.create(registration=registration, field_key='consent', file=image_upload(), original_name='consent.png')
        payment = Payment.objects.create(registration=registration, amount=100, receipt=image_upload('receipt.png'))
        configuration = PaymentConfiguration.objects.create()
        self.assertEqual(self.client.get(reverse('admin:index')).status_code, 200)
        for instance in [article, program, registration, payment, configuration]:
            label = f'{instance._meta.app_label}_{instance._meta.model_name}'
            for name, args in [(f'admin:{label}_changelist', []), (f'admin:{label}_change', [instance.pk])]:
                with self.subTest(url=name):
                    response = self.client.get(reverse(name, args=args))
                    self.assertEqual(response.status_code, 200)
        for model in ['news_article', 'programs_program', 'accounts_customuser']:
            self.assertEqual(self.client.get(reverse(f'admin:{model}_add')).status_code, 200)

    def test_admin_program_inline_form_creates_program_and_dynamic_field(self):
        response = self.client.post(reverse('admin:programs_program_add'), {
            'title': 'Test camp', 'kind': 'camp', 'description': 'Text', 'status': 'published',
            'registration_open': 'on', 'price': '0', 'capacity_mode': 'shared',
            'fields-TOTAL_FORMS': '2', 'fields-INITIAL_FORMS': '0', 'fields-MIN_NUM_FORMS': '0', 'fields-MAX_NUM_FORMS': '1000',
            'fields-0-key': 'mobile', 'fields-0-label': 'Mobile', 'fields-0-kind': 'phone', 'fields-0-required': 'on',
            'fields-0-system_role': 'registrant_mobile', 'fields-0-position': '0',
            'fields-1-key': 'diet', 'fields-1-label': 'Diet', 'fields-1-kind': 'select', 'fields-1-required': 'on',
            'fields-1-choices': '["normal", "vegetarian"]', 'fields-1-position': '1', '_save': 'Save',
        }, format='multipart')
        self.assertEqual(response.status_code, 302)
        program = Program.objects.get()
        self.assertEqual(set(program.fields.values_list('key', flat=True)), {'mobile', 'diet'})

    def test_api_discovery_and_schema_are_public(self):
        self.client.logout()
        for path in ['/', '/api/v1/', '/api/docs/', '/api/schema/']:
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 200)
