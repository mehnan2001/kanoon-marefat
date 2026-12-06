import shutil
import tempfile
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.utils import timezone

from news.models import Article
from payments.models import Payment
from programs.models import Program
from registrations.models import Registration
from sitecontent.demo_safety import database_identity
from sitecontent.management.commands.seed_demo_data import Command, EXPECTED_RECORDS
from sitecontent.models import DemoDataset, GalleryImage
from core.testing import image_upload


class DemoSeederTests(TestCase):
    def setUp(self):
        self.media = tempfile.mkdtemp(prefix='marefat-seed-test-')
        self.addCleanup(shutil.rmtree, self.media)
        override = override_settings(MEDIA_ROOT=self.media)
        override.enable(); self.addCleanup(override.disable)

    def seed(self, **options):
        # Unit tests use Django's isolated DB; the real guard is separately
        # tested, and the actual command is exercised on db.demo.sqlite3.
        with patch('sitecontent.management.commands.seed_demo_data.database_identity', return_value='test-db'):
            call_command('seed_demo_data', stdout=StringIO(), **options)

    def test_opt_in_and_database_guard(self):
        for options in [dict(DEBUG=False,ALLOW_DEMO_SEEDING=True), dict(DEBUG=True,ALLOW_DEMO_SEEDING=False), dict(DEBUG=True,ALLOW_DEMO_SEEDING=True,DJANGO_ENV='production')]:
            with override_settings(**options), self.assertRaises(CommandError):
                database_identity()
        with override_settings(DEBUG=True,ALLOW_DEMO_SEEDING=True,DJANGO_ENV='development'), self.assertRaises(CommandError):
            database_identity()  # Django test DB is not the approved file.

    def test_counts_repeat_capacity_and_dates(self):
        self.seed()
        self.assertEqual(DemoDataset.objects.get().records.count(),EXPECTED_RECORDS)
        self.assertEqual(Article.objects.filter(status='published').count(),6)
        self.assertEqual(Article.objects.filter(status='draft').count(),2)
        self.assertEqual(Program.objects.filter(kind='class').count(),6)
        self.assertEqual(Program.objects.filter(kind='camp').count(),5)
        self.assertEqual(Program.objects.filter(kind='event').count(),6)
        self.assertGreaterEqual(Program.objects.filter(kind='event',starts_at__gt=timezone.now()).count(),3)
        self.assertEqual(GalleryImage.objects.count(),15)
        self.assertEqual(Registration.objects.count(),10)
        self.assertEqual(Payment.objects.count(),0)
        for user in get_user_model().objects.all():
            self.assertFalse(user.is_staff or user.is_superuser or user.has_usable_password())
            self.assertTrue(user.email.endswith('@example.invalid'))
        files = sorted(str(path) for path in Path(self.media).rglob('*.webp'))
        self.seed()
        self.assertEqual(Registration.objects.count(),10)
        self.assertEqual(files,sorted(str(path) for path in Path(self.media).rglob('*.webp')))
        response=self.client.get('/api/v1/programs/?upcoming=true')
        times=[item['starts_at'] for item in response.json()['results']]
        self.assertEqual(times,sorted(times))
        data=self.client.get('/api/v1/programs/?kind=class').json()['results']
        self.assertEqual(sum(item['registration_state']=='full' for item in data),1)
        self.assertTrue(any(item['remaining_capacity']==1 for item in data))

    def test_failure_rolls_back_records_and_new_files(self):
        own=Command.own
        def fail(command,key,obj):
            if key=='class-2': raise RuntimeError('Injected seeding failure')
            return own(command,key,obj)
        with patch.object(Command,'own',fail), self.assertRaises(RuntimeError): self.seed()
        self.assertEqual(DemoDataset.objects.count(),0)
        self.assertEqual(Article.objects.count(),0)
        self.assertEqual(Program.objects.count(),0)
        self.assertEqual(list(Path(self.media).rglob('*.webp')),[])

    def test_clear_requires_confirmation_and_preserves_unowned_records(self):
        real=Article.objects.create(title='برگزاری مراسم دعای کمیل',body='<p>خبر واقعی</p>',cover=image_upload('real.png'))
        real_file=Path(real.cover.path)
        user=get_user_model().objects.create_user(username='real-user')
        self.seed()
        with patch('builtins.input',return_value='cancel'), self.assertRaises(CommandError): self.seed(clear=True)
        self.assertEqual(Registration.objects.count(),10)
        with patch('builtins.input',return_value='CLEAR marefat-demo-v1'): self.seed(clear=True)
        self.assertTrue(Article.objects.filter(pk=real.pk).exists())
        self.assertTrue(get_user_model().objects.filter(pk=user.pk).exists())
        self.assertEqual(Article.objects.count(),1)
        self.assertEqual(Program.objects.count(),0)
        self.assertEqual(DemoDataset.objects.count(),0)
        self.assertEqual(list(Path(self.media).rglob('*.webp')),[])
        self.assertTrue(real_file.is_file())

    def test_edited_record_is_never_overwritten_or_deleted(self):
        self.seed()
        obj=Article.objects.first(); obj.title='ویرایش دستی'; obj.save()
        with self.assertRaises(CommandError): self.seed()
        with patch('builtins.input') as confirm, self.assertRaises(CommandError): self.seed(clear=True)
        confirm.assert_not_called()
        obj.refresh_from_db(); self.assertEqual(obj.title,'ویرایش دستی')

    def test_unowned_registration_and_financial_references_block_clear(self):
        self.seed()
        program=Program.objects.first()
        registration=Registration.objects.create(program=program,full_name='ثبت‌نام واقعی',phone='00000000000',amount=0,status='confirmed')
        with self.assertRaises(CommandError): self.seed(clear=True)
        registration.delete()  # This test created the isolated record above.
        owned=Registration.objects.first()
        Payment.objects.create(registration=owned,amount=100,reference='test-only')
        with self.assertRaises(CommandError): self.seed(clear=True)
        self.assertEqual(Payment.objects.count(),1)

    def test_media_shared_with_unowned_content_blocks_clear(self):
        self.seed()
        image=GalleryImage.objects.first()
        real=Article.objects.create(title='خبر مستقل',body='<p>محتوا</p>',cover=image.image.name)
        with self.assertRaises(CommandError): self.seed(clear=True)
        self.assertTrue(Path(real.cover.path).is_file())

    def test_modified_media_blocks_clear(self):
        self.seed()
        image=GalleryImage.objects.first()
        Path(image.image.path).write_bytes(b'changed in isolated test media')
        with self.assertRaises(CommandError): self.seed(clear=True)
        self.assertEqual(GalleryImage.objects.count(),15)
