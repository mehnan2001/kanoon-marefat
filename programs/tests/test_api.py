from importlib import import_module
from types import SimpleNamespace

from django.apps import apps
from django.db import connection
from django.urls import reverse

from core.testing import MediaAPITestCase
from programs.models import Program, FormField


class ProgramTests(MediaAPITestCase):
    def test_visibility_and_staff_form_builder(self):
        program = Program.objects.create(title='Camp', description='Text', kind='camp', status='published')
        Program.objects.create(title='Draft', description='Secret')
        self.assertEqual(self.client.get(reverse('program-list')).data['count'], 1)
        self.assertEqual(self.client.get(reverse('program-list') + '?kind=class').data['count'], 0)
        url = reverse('program-form-fields', args=[program.pk])
        fields = [{'key': 'diet', 'label': 'Diet', 'kind': 'select', 'choices': ['normal', 'vegetarian']}]
        self.assertEqual(self.client.put(url, fields).status_code, 401)
        self.as_staff()
        response = self.client.put(url, fields)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(FormField.objects.get(program=program).choices, ['normal', 'vegetarian'])
        invalid = self.client.put(url, [{'key': 'diet', 'label': 'Diet', 'kind': 'select'}])
        self.assertEqual(invalid.status_code, 400)
        self.assertEqual(program.fields.count(), 1)
        self.assertEqual(self.client.put(url, fields + fields).status_code, 400)

    def test_invalid_price_and_registration_dates(self):
        self.as_staff()
        response = self.client.post(reverse('program-list'), {'title': 'Bad', 'description': 'Text', 'price': -1})
        self.assertEqual(response.status_code, 400)
        response = self.client.post(reverse('program-list'), {
            'title': 'Bad', 'description': 'Text', 'registration_starts_at': '2027-02-02T00:00:00Z',
            'registration_ends_at': '2027-01-01T00:00:00Z',
        })
        self.assertEqual(response.status_code, 400)

    def test_legacy_import_preserves_data_and_is_idempotent(self):
        from courses.models import CourseModel, CategoryModel
        category = CategoryModel.objects.create(title='Science')
        course = CourseModel.objects.create(title='Legacy', description='Old description', price=50000, category=category, poster='course_posters/old.jpg')
        migration = import_module('programs.migrations.0002_import_legacy_courses')
        editor = SimpleNamespace(connection=connection)
        migration.import_courses(apps, editor)
        migration.import_courses(apps, editor)
        program = Program.objects.get(legacy_course_id=course.pk)
        self.assertEqual(program.title, course.title)
        self.assertEqual(program.price, course.price)
        self.assertEqual(program.category, category.title)
        self.assertEqual(program.poster.name, course.poster.name)
        self.assertFalse(program.registration_open)
