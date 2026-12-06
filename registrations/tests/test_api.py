import json
from datetime import timedelta

from django.urls import reverse
from django.utils import timezone
from django.core.files.uploadedfile import SimpleUploadedFile

from core.testing import MediaAPITestCase, image_upload
from programs.models import Program, FormField
from registrations.models import Registration
from registrations.tests.access import access_headers


class RegistrationTests(MediaAPITestCase):
    def setUp(self):
        super().setUp()
        self.program = Program.objects.create(title='Camp', description='Text', kind='camp', status='published',
                                              registration_open=True, login_required=False, legacy_identity_fields=True)
        self.url = reverse('registration-list')

    def payload(self, **kwargs):
        return {'program': self.program.pk, 'full_name': 'Guest Student', 'phone': '09123456789', 'answers': {}, **kwargs}

    def test_free_guest_registration_and_private_tracking(self):
        response = self.client.post(self.url, self.payload(status='confirmed', amount=1, user=self.staff.pk))
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response['Cache-Control'], 'private, no-store')
        registration = Registration.objects.get()
        self.assertIsNone(registration.user)
        self.assertEqual(registration.status, 'confirmed')
        detail = reverse('registration-detail', args=[registration.pk])
        self.assertEqual(self.client.get(detail).status_code, 401)
        self.assertEqual(self.client.get(self.url).status_code, 401)
        self.assertNotIn('tracking_token',response.data)
        response=self.client.get(detail,**access_headers(registration))
        self.assertEqual(response.status_code,200)
        self.assertNotIn('tracking_token',response.data)

    def test_login_requirement_is_per_program_and_owner_list_is_private(self):
        self.program.login_required = True
        self.program.save()
        self.assertEqual(self.client.post(self.url, self.payload()).status_code, 401)
        self.as_user()
        response = self.client.post(self.url, self.payload())
        self.assertEqual(response.status_code, 201, response.data)
        registration = Registration.objects.get()
        self.assertEqual(registration.user, self.user)
        detail = reverse('registration-detail', args=[registration.pk])
        self.assertEqual(self.client.get(detail).status_code, 403)
        self.assertEqual(self.client.get(self.url).data['count'], 1)
        other = type(self.user).objects.create_user(username='other')
        self.client.force_authenticate(other)
        self.assertEqual(self.client.get(detail).status_code, 403)
        self.assertEqual(self.client.get(self.url).data['count'], 0)

    def test_closed_future_expired_and_draft_programs_reject_registration(self):
        changes = [
            {'registration_open': False},
            {'registration_starts_at': timezone.now() + timedelta(days=1)},
            {'registration_ends_at': timezone.now() - timedelta(days=1)},
            {'status': 'draft'},
        ]
        for values in changes:
            with self.subTest(values=values):
                Program.objects.filter(pk=self.program.pk).update(**values)
                self.assertEqual(self.client.post(self.url, self.payload()).status_code, 400)
                self.assertFalse(Registration.objects.exists())
                Program.objects.filter(pk=self.program.pk).update(registration_open=True, registration_starts_at=None,
                                                                 registration_ends_at=None, status='published')

    def test_paid_registration_cannot_override_server_price(self):
        self.program.price = 250000
        self.program.save()
        response = self.client.post(self.url, self.payload(amount=0, status='confirmed'))
        self.assertEqual(response.status_code, 201)
        registration = Registration.objects.get()
        self.assertEqual(registration.amount, 250000)
        self.assertEqual(registration.status, 'awaiting_payment')
        self.program.price = 500000
        self.program.save()
        registration.refresh_from_db()
        self.assertEqual(registration.amount, 250000)

    def test_dynamic_fields_required_types_options_and_snapshot(self):
        FormField.objects.create(program=self.program, key='age', label='Age', kind='integer')
        FormField.objects.create(program=self.program, key='diet', label='Diet', kind='select', choices=['normal', 'vegetarian'])
        FormField.objects.create(program=self.program, key='consent', label='Consent', kind='boolean')
        for answers in [{}, {'age': '12', 'diet': 'normal', 'consent': True},
                        {'age': 12, 'diet': 'other', 'consent': True},
                        {'age': 12, 'diet': 'normal', 'consent': 'yes'},
                        {'age': 12, 'diet': 'normal', 'consent': True, 'unknown': 1}, []]:
            with self.subTest(answers=answers):
                self.assertEqual(self.client.post(self.url, self.payload(answers=answers)).status_code, 400)
        response = self.client.post(self.url, self.payload(answers={'age': 12, 'diet': 'normal', 'consent': False}))
        self.assertEqual(response.status_code, 201, response.data)
        self.program.fields.all().delete()
        registration = Registration.objects.get()
        self.assertEqual(len(registration.form_snapshot), 3)
        self.assertEqual(registration.answers['age'], 12)
        self.assertIs(registration.answers['consent'], False)

    def test_other_dynamic_field_types(self):
        for key, kind, choices in [('notes', 'textarea', []), ('birthday', 'date', []), ('height', 'decimal', []),
                                    ('email', 'email', []), ('phone', 'phone', []), ('activities', 'multiselect', ['a', 'b'])]:
            FormField.objects.create(program=self.program, key=key, label=key, kind=kind, choices=choices)
        answers = {'notes': 'Hello', 'birthday': '2010-02-02', 'height': '150.5',
                   'email': 'parent@example.com', 'phone': '09123456789', 'activities': ['a', 'b']}
        self.assertEqual(self.client.post(self.url, self.payload(answers=answers)).status_code, 201)
        for key, invalid in [('birthday', '2010-02-31'), ('height', 'NaN'), ('email', 'bad'),
                             ('phone', '123'), ('activities', ['a', 'a'])]:
            with self.subTest(key=key):
                self.assertEqual(self.client.post(self.url, self.payload(answers={**answers, key: invalid})).status_code, 400)

    def test_private_file_upload_and_download(self):
        FormField.objects.create(program=self.program, key='consent_file', label='Consent file', kind='file')
        self.assertEqual(self.client.post(self.url, self.payload()).status_code, 400)
        response = self.client.post(self.url, self.payload(answers=json.dumps({}), file_consent_file=image_upload()), format='multipart')
        self.assertEqual(response.status_code, 201, response.data)
        attachment = Registration.objects.get().attachments.get()
        self.assertTrue(attachment.file.storage.exists(attachment.file.name))
        url = reverse('registration-attachment', kwargs={'pk': attachment.registration_id, 'attachment_id': attachment.pk})
        self.assertEqual(self.client.get(url).status_code, 401)
        downloaded = self.client.get(url, **access_headers(Registration.objects.get()))
        self.assertEqual(downloaded.status_code, 200)
        self.assertTrue(downloaded['Content-Disposition'].startswith('attachment;'))
        self.assertTrue(b''.join(downloaded.streaming_content).startswith(b'\x89PNG'))
        self.assertEqual(self.client.get('/media/' + attachment.file.name).status_code, 404)

    def test_fake_or_oversized_file_is_rejected(self):
        FormField.objects.create(program=self.program, key='document', label='Document', kind='file')
        for upload in [SimpleUploadedFile('bad.png', b'not an image'),
                       SimpleUploadedFile('bad.pdf', b'not a pdf'),
                       SimpleUploadedFile('bad.html', b'<script></script>'),
                       SimpleUploadedFile('large.pdf', b'%PDF-' + b'x' * (5 * 1024 * 1024))]:
            with self.subTest(name=upload.name):
                response = self.client.post(self.url, self.payload(answers='{}', file_document=upload), format='multipart')
                self.assertEqual(response.status_code, 400, response.data)
        self.assertFalse(Registration.objects.exists())

    def test_capacity_cancellation_and_program_delete_protection(self):
        self.program.capacity = 1
        self.program.save()
        response = self.client.post(self.url, self.payload())
        self.assertEqual(response.status_code, 201)
        self.assertEqual(self.client.post(self.url, self.payload()).status_code, 400)
        self.as_staff()
        self.assertEqual(self.client.delete(reverse('program-detail', args=[self.program.pk])).status_code, 400)
        self.assertEqual(self.client.post(reverse('registration-cancel', args=[response.data['id']]),{'reason':'Test cancellation'}).status_code, 200)
        self.as_guest()
        self.assertEqual(self.client.post(self.url, self.payload()).status_code, 201)

    def test_staff_can_request_only_their_own_registrations(self):
        self.client.post(self.url, self.payload())
        self.as_staff()
        self.client.post(self.url, self.payload())
        self.assertEqual(self.client.get(self.url).data['count'], 2)
        mine = self.client.get(self.url + '?mine=1')
        self.assertEqual(mine.data['count'], 1)
        self.assertEqual(mine.data['results'][0]['full_name'], 'Guest Student')

    def test_past_camp_or_event_rejects_registration_on_server(self):
        for kind in ['camp','event']:
            Program.objects.filter(pk=self.program.pk).update(kind=kind,starts_at=timezone.now()-timedelta(hours=1),registration_open=True)
            response=self.client.post(self.url,self.payload())
            self.assertEqual(response.status_code,400)
            self.assertFalse(Registration.objects.exists())

    def test_authenticated_account_can_register_independent_participants(self):
        self.as_user()
        first=self.client.post(self.url,self.payload())
        self.assertEqual(first.status_code,201)
        second=self.client.post(self.url,self.payload())
        self.assertEqual(second.status_code,201)
        self.assertEqual(Registration.objects.count(),2)
        Registration.objects.filter(pk=first.data['id']).update(status='cancelled')
        self.assertEqual(self.client.post(self.url,self.payload()).status_code,201)

    def test_guests_can_register_different_family_members_with_shared_contact(self):
        self.assertEqual(self.client.post(self.url,self.payload(full_name='First member')).status_code,201)
        self.assertEqual(self.client.post(self.url,self.payload(full_name='Second member')).status_code,201)
        self.assertEqual(Registration.objects.count(),2)

    def test_session_registration_requires_csrf(self):
        from rest_framework.test import APIClient
        client=APIClient(enforce_csrf_checks=True)
        client.force_login(self.user)
        self.assertEqual(client.post(self.url,self.payload(),format='json').status_code,403)
        client.get('/')
        csrf=client.cookies['csrftoken'].value
        self.assertEqual(client.post(self.url,self.payload(),format='json',HTTP_X_CSRFTOKEN=csrf).status_code,201)
