from datetime import datetime, timezone as utc_timezone

from django.contrib.admin.sites import AdminSite
from django import forms
from django.core.exceptions import ValidationError
from django.test import RequestFactory, SimpleTestCase

from core.persian_admin import PersianDateTimeField
from news.admin import ArticleAdmin
from news.models import Article
from programs.admin import ProgramAdmin
from programs.models import Program


class PersianAdminDateTests(SimpleTestCase):
    def test_persian_date_and_tehran_time(self):
        field = PersianDateTimeField()
        self.assertEqual(field.clean('۱۴۰۵/۰۱/۰۱ ۱۲:۳۰').astimezone(utc_timezone.utc), datetime(2026, 3, 21, 9, 0, tzinfo=utc_timezone.utc))
        self.assertEqual(field.prepare_value(datetime(2026, 3, 21, 9, 0, tzinfo=utc_timezone.utc)), '1405/01/01 12:30')
        for value in ('۱۴۰۲/۱۲/۳۰ ۱۲:۳۰', '2026-03-21 12:30', '۱۴۰۵/۰۱/۰۱ ۲۵:۰۰'):
            with self.assertRaises(ValidationError):
                field.clean(value)

    def test_built_in_admin_uses_persian_fields(self):
        request = RequestFactory().get('/')
        for admin_class, model, field_name in [(ProgramAdmin, Program, 'starts_at'), (ArticleAdmin, Article, 'published_at')]:
            field = admin_class(model, AdminSite()).formfield_for_dbfield(model._meta.get_field(field_name), request)
            self.assertIsInstance(field, PersianDateTimeField)
            self.assertIsInstance(field.widget, forms.TextInput)
