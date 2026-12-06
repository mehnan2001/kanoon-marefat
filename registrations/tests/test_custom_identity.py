from copy import deepcopy

from django.urls import reverse

from core.testing import MediaAPITestCase
from programs.models import Program, FormField
from programs.serializers import FormFieldSerializer
from registrations.models import Registration


class CustomIdentityTests(MediaAPITestCase):
    def setUp(self):
        super().setUp()
        self.program = Program.objects.create(title='Custom', description='Text', status='published',
                                              registration_open=True, login_required=False)
        self.url = reverse('registration-list')

    def submit(self, answers=None, **extra):
        return self.client.post(self.url, {'program': self.program.pk, 'answers': answers or {}, **extra})

    def test_empty_guest_form_and_secure_tracking(self):
        self.assertFalse(self.program.legacy_identity_fields)
        self.assertFalse(self.program.fields.exists())
        response = self.submit(full_name=['ignored'], phone='invalid', email='invalid')
        self.assertEqual(response.status_code, 201, response.data)
        registration = Registration.objects.get()
        self.assertEqual((registration.full_name, registration.phone, registration.email), ('', '', ''))
        self.assertEqual(registration.answers, {})
        self.assertEqual(registration.form_snapshot, [])
        detail = reverse('registration-detail', args=[registration.pk])
        self.assertEqual(self.client.get(detail).status_code, 401)
        self.assertEqual(self.client.get(detail, HTTP_X_REGISTRATION_TOKEN='wrong').status_code, 401)
        self.assertNotIn('tracking_token',response.data)
        result=self.client.post(reverse('registration-public-status'),{'tracking_code':registration.tracking_code})
        self.assertEqual(result.status_code,200)
        self.assertNotIn('answers',result.data)

    def test_bound_answers_are_editable_without_mutating_profile(self):
        self.user.first_name = 'Original'
        self.user.email = 'original@example.invalid'
        self.user.save()
        original = deepcopy(type(self.user).objects.values().get(pk=self.user.pk))
        for key, kind, source in [('first','text','first_name'), ('last','text','last_name'),
                                  ('mobile','phone','phone_number'), ('mail','email','email')]:
            FormField.objects.create(program=self.program, key=key, label=key, kind=kind,
                                     profile_source=source, required=False)
        self.as_user()
        response = self.submit({'first':'Edited', 'last':'Person', 'mail':'edited@example.invalid'})
        self.assertEqual(response.status_code, 201, response.data)
        registration = Registration.objects.get()
        self.assertEqual((registration.full_name, registration.phone), ('Edited Person', ''))
        self.assertEqual(registration.user_id, self.user.pk)
        self.assertEqual(registration.answers['first'], 'Edited')
        self.assertEqual(registration.form_snapshot[0]['profile_source'], 'first_name')
        self.assertEqual(type(self.user).objects.values().get(pk=self.user.pk), original)
        other = type(self.user).objects.create_user(username='other-viewer')
        self.client.force_authenticate(other)
        self.assertEqual(self.client.get(reverse('registration-detail', args=[registration.pk])).status_code, 403)

    def test_only_active_defined_fields_are_validated(self):
        field = FormField.objects.create(program=self.program, key='mobile', label='Mobile', kind='phone',
                                         profile_source='phone_number')
        self.assertEqual(self.submit().status_code, 400)
        self.assertEqual(self.submit({'mobile':'invalid'}).status_code, 400)
        field.is_active = False
        field.save()
        self.assertEqual(self.submit({'mobile':'00000000000'}).status_code, 400)
        self.assertEqual(self.submit().status_code, 201)

    def test_legacy_form_is_preserved_until_explicit_conversion(self):
        self.program.legacy_identity_fields = True
        self.program.save()
        self.assertEqual(self.submit().status_code, 400)
        response = self.submit(full_name='Legacy', phone='00000000000')
        self.assertEqual(response.status_code, 201, response.data)
        history = deepcopy(Registration.objects.values().get())
        self.as_staff()
        url = reverse('program-form-fields', args=[self.program.pk])
        self.assertEqual(self.client.put(url, {'fields':[]}).status_code, 200)
        self.program.refresh_from_db()
        self.assertTrue(self.program.legacy_identity_fields)
        self.assertEqual(self.client.put(url, {'fields':[], 'convert_legacy':True}).status_code, 200)
        self.program.refresh_from_db()
        self.assertFalse(self.program.legacy_identity_fields)
        self.assertEqual(Registration.objects.values().get(), history)
        self.as_guest()
        self.assertEqual(self.submit().status_code, 201)

    def test_profile_binding_must_match_input_type(self):
        serializer = FormFieldSerializer(data={'key':'bad', 'label':'Bad', 'kind':'integer',
                                              'profile_source':'email'})
        self.assertFalse(serializer.is_valid())

    def test_profile_fields_can_be_reordered_and_explicitly_removed(self):
        first=FormField.objects.create(program=self.program,key='first',label='First',kind='text',profile_source='first_name')
        mobile=FormField.objects.create(program=self.program,key='mobile',label='Mobile',kind='phone',profile_source='phone_number',position=1)
        self.as_staff()
        url=reverse('program-form-fields',args=[self.program.pk])
        response=self.client.put(url,{'fields':[
            {**FormFieldSerializer(mobile).data,'position':0,'required':False},
            {**FormFieldSerializer(first).data,'position':1}]})
        self.assertEqual(response.status_code,200,response.data)
        self.assertEqual([(field['id'],field['key']) for field in response.data],[(mobile.pk,'mobile'),(first.pk,'first')])
        response=self.client.put(url,{'fields':[response.data[1]],'deleted_ids':[mobile.pk]})
        self.assertEqual(response.status_code,200,response.data)
        self.assertTrue(FormField.all_objects.filter(pk=mobile.pk,is_active=False).exists())
