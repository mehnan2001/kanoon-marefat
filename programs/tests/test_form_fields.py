from copy import deepcopy
from unittest.mock import patch

from django.urls import reverse

from core.testing import MediaAPITestCase
from programs.form_fields import save_form_fields
from programs.models import Program, FormField
from programs.serializers import FormFieldSerializer
from registrations.models import Registration


class StableFormFieldTests(MediaAPITestCase):
    def setUp(self):
        super().setUp()
        self.program = Program.objects.create(title='Program',description='Text',status='published',
                                              registration_open=True,login_required=False)
        self.age = FormField.objects.create(program=self.program,key='age',label='Age',kind='integer')
        self.diet = FormField.objects.create(program=self.program,key='diet',label='Diet',kind='select',
                                             choices=['normal','vegetarian'],position=1)
        result=self.client.post(reverse('registration-list'),{'program':self.program.pk,'full_name':'Test',
            'phone':'00000000000','answers':{'age':14,'diet':'normal'}})
        self.assertEqual(result.status_code,201,result.data)
        self.registration_id=result.data['id']
        self.previous=deepcopy(Registration.objects.values().get(pk=self.registration_id))
        self.url=reverse('program-form-fields',args=[self.program.pk])
        self.as_staff()

    def field(self,obj,**changes):
        return {**dict(FormFieldSerializer(obj).data),**changes}

    def save(self,fields,deleted_ids=None):
        return self.client.put(self.url,{'fields':fields,'deleted_ids':deleted_ids or []})

    def assert_history_unchanged(self):
        self.assertEqual(Registration.objects.values().get(pk=self.registration_id),self.previous)

    def test_edit_keeps_id_and_key_and_all_registration_data(self):
        response=self.save([self.field(self.age,label='Age in years',help_text='Enter age',required=False),self.field(self.diet)])
        self.assertEqual(response.status_code,200,response.data)
        self.age.refresh_from_db()
        self.assertEqual((self.age.pk,self.age.key,self.age.label),(response.data[0]['id'],'age','Age in years'))
        self.assertEqual(FormField.all_objects.count(),2)
        self.assert_history_unchanged()

    def test_reordering_and_repeated_save_keep_identity(self):
        fields=[self.field(self.diet,position=0),self.field(self.age,position=1)]
        for _ in range(2):
            response=self.save(fields)
            self.assertEqual(response.status_code,200,response.data)
            self.assertEqual([(item['id'],item['key']) for item in response.data],[(self.diet.pk,'diet'),(self.age.pk,'age')])
        self.assertEqual(FormField.all_objects.count(),2)
        self.assert_history_unchanged()

    def test_new_field_only_creates_one_new_identity(self):
        response=self.save([self.field(self.age),self.field(self.diet),
                            {'key':'notes','label':'Notes','kind':'textarea','required':False,'position':2}])
        self.assertEqual(response.status_code,200,response.data)
        self.assertEqual(FormField.all_objects.count(),3)
        self.assertEqual([item['id'] for item in response.data[:2]],[self.age.pk,self.diet.pk])
        self.assert_history_unchanged()

    def test_omission_or_empty_legacy_list_cannot_delete(self):
        self.assertEqual(self.save([self.field(self.age)]).status_code,400)
        self.assertEqual(self.client.put(self.url,[]).status_code,400)
        self.assertEqual(self.program.fields.count(),2)

    def test_explicit_removal_archives_and_new_submissions_use_only_active_fields(self):
        response=self.save([self.field(self.age)],[self.diet.pk])
        self.assertEqual(response.status_code,200,response.data)
        self.assertFalse(FormField.all_objects.get(pk=self.diet.pk).is_active)
        self.assertEqual(FormField.all_objects.count(),2)
        self.assertEqual(list(self.program.fields.values_list('key',flat=True)),['age'])
        detail=self.client.get(reverse('program-detail',args=[self.program.pk]))
        self.assertEqual([item['key'] for item in detail.data['fields']],['age'])
        self.as_guest()
        result=self.client.post(reverse('registration-list'),{'program':self.program.pk,'full_name':'Next',
            'phone':'00000000000','answers':{'age':15}})
        self.assertEqual(result.status_code,201,result.data)
        self.assertEqual([item['key'] for item in result.data['form_snapshot']],['age'])
        self.assert_history_unchanged()

    def test_key_change_or_reuse_is_rejected(self):
        self.assertEqual(self.save([self.field(self.age,key='different_question'),self.field(self.diet)]).status_code,400)
        self.assertEqual(self.save([self.field(self.age),{'key':'diet','label':'Different question','kind':'text'}],[self.diet.pk]).status_code,400)
        self.assertEqual(self.save([self.field(self.age)],[self.diet.pk]).status_code,200)
        self.assertEqual(self.save([self.field(self.age),{'key':'diet','label':'New question','kind':'text'}]).status_code,400)
        self.assertEqual(self.save([self.field(self.age),self.field(self.diet)]).status_code,400)
        self.assert_history_unchanged()

    def test_keys_from_older_physically_deleted_fields_remain_reserved(self):
        self.diet.delete()  # Simulate the previous implementation's stored history.
        response=self.save([self.field(self.age),{'key':'diet','label':'Different question','kind':'text'}])
        self.assertEqual(response.status_code,400)
        self.assert_history_unchanged()

    def test_foreign_ids_duplicates_and_conflicting_delete_are_rejected(self):
        other=Program.objects.create(title='Other',description='Other')
        foreign=FormField.objects.create(program=other,key='other',label='Other')
        cases=[
            ([self.field(self.age),self.field(self.diet),self.field(foreign)],[]),
            ([self.field(self.age),self.field(self.diet)],[foreign.pk]),
            ([self.field(self.age),self.field(self.age,key='duplicate'),self.field(self.diet)],[]),
            ([self.field(self.age),self.field(self.diet)],[self.diet.pk]),
            ([self.field(self.age)],[self.diet.pk,self.diet.pk]),
        ]
        for fields,removed in cases:
            self.assertEqual(self.save(fields,removed).status_code,400)
            self.assertEqual(self.program.fields.count(),2)
        self.assert_history_unchanged()

    def test_failure_rolls_back_updates_and_new_fields(self):
        original_save=FormField.save
        def fail(field,*args,**kwargs):
            if field.pk==self.diet.pk: raise RuntimeError('Injected save failure')
            return original_save(field,*args,**kwargs)
        with patch.object(FormField,'save',new=fail),self.assertRaises(RuntimeError):
            save_form_fields(program_id=self.program.pk,fields=[self.field(self.age,label='Changed'),
                {'key':'new_field','label':'New','kind':'text'},self.field(self.diet)],deleted_ids=[])
        self.age.refresh_from_db()
        self.assertEqual(self.age.label,'Age')
        self.assertEqual(FormField.all_objects.count(),2)
        self.assert_history_unchanged()

    def test_only_staff_can_save_and_legacy_array_can_update_by_id(self):
        fields=[self.field(self.age),self.field(self.diet)]
        self.as_guest(); self.assertEqual(self.save(fields).status_code,401)
        self.as_user(); self.assertEqual(self.save(fields).status_code,403)
        self.as_staff()
        result=self.client.put(self.url,fields)
        self.assertEqual(result.status_code,200,result.data)
        self.assertEqual([item['id'] for item in result.data],[self.age.pk,self.diet.pk])
