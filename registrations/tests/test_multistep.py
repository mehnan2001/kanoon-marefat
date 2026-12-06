from copy import deepcopy
from unittest.mock import patch

from django.urls import reverse

from core.testing import MediaAPITestCase, image_upload
from programs.models import Program, FormField
from programs.serializers import FormFieldSerializer
from registrations.models import Registration


class MultistepRegistrationTests(MediaAPITestCase):
    def setUp(self):
        super().setUp()
        self.program=Program.objects.create(title='Multi',description='Text',status='published',registration_open=True,login_required=False)
        definitions=[
            dict(key='first',label='اطلاعات پایه',kind='page_break',required=False),
            dict(key='age',label='سن',kind='integer',validation={'min':10,'max':18}),
            dict(key='second',label='اطلاعات تکمیلی',kind='page_break',required=False),
            dict(key='heading',label='پرسش‌های برنامه',kind='section_heading',content='راهنما',required=False),
            dict(key='intro',label='توضیحات',kind='static_text',content='پاراگراف اول\n\nپاراگراف دوم',required=False),
            dict(key='rules',label='قوانین اردو',kind='rules',content='نسخه اول قوانین\n\nهمراه داشتن رضایت ولی',required=False),
            dict(key='accept',label='قوانین را می‌پذیرم',kind='acceptance',rules_key='rules'),
            dict(key='divider',label='جداکننده',kind='divider',required=False),
            dict(key='document',label='رضایت‌نامه',kind='file'),
        ]
        self.fields=[FormField.objects.create(program=self.program,position=i,**data) for i,data in enumerate(definitions)]

    def payload(self,**changes):
        from programs.form_schema import form_revision
        return {'program':self.program.pk,'full_name':'Test','phone':'00000000000',
                'form_revision':form_revision(list(self.program.fields.all())),
                'answers':{'age':14,'accept':True},**changes}

    def post(self,answers=None,**changes):
        import json
        data=self.payload(**changes)
        if answers is not None: data['answers']=answers
        data['answers']=json.dumps(data['answers'])
        data['file_document']=image_upload()
        return self.client.post(reverse('registration-list'),data,format='multipart')

    def test_guest_multistep_snapshot_and_private_file(self):
        response=self.post()
        self.assertEqual(response.status_code,201,response.data)
        self.assertEqual(response.data['answers'].keys(),{'age','accept','document'})
        snapshot=response.data['form_snapshot']
        self.assertEqual([item['key'] for item in snapshot],[field.key for field in self.fields])
        self.assertEqual(snapshot[1]['page_index'],0)
        self.assertEqual(snapshot[6]['page_index'],1)
        self.assertEqual(snapshot[6]['rules_text'],'نسخه اول قوانین\n\nهمراه داشتن رضایت ولی')
        self.assertEqual(snapshot[6]['rules_version'],snapshot[5]['rules_version'])
        attachment=Registration.objects.get().attachments.get()
        self.assertEqual(self.client.get(reverse('registration-attachment',kwargs={'pk':response.data['id'],'attachment_id':attachment.pk})).status_code,401)

    def test_required_acceptance_rejects_false_missing_and_strings(self):
        for value in [False,None,'true',1]:
            response=self.post(answers={'age':14,'accept':value})
            self.assertEqual(response.status_code,400,response.data)
            self.assertIn('accept',response.data['answers'])
        self.assertEqual(Registration.objects.count(),0)

    def test_all_pages_revalidated_and_display_answers_rejected(self):
        for answers in [{'accept':True},{'age':8,'accept':True},{'age':14,'accept':True,'rules':'injected'}, {'age':14,'accept':True,'second':'fake'}]:
            self.assertEqual(self.post(answers=answers).status_code,400)
        self.assertEqual(Registration.objects.count(),0)

    def test_rules_edits_preserve_prior_snapshot_and_identity(self):
        response=self.post(); self.assertEqual(response.status_code,201,response.data)
        registration=Registration.objects.get(); before=deepcopy(registration.form_snapshot)
        self.as_staff()
        fields=[dict(FormFieldSerializer(field).data) for field in self.fields]
        fields[5]['content']='نسخه دوم قوانین'
        fields[1]['label']='سن به سال'
        result=self.client.put(reverse('program-form-fields',args=[self.program.pk]),{'fields':fields,'deleted_ids':[]})
        self.assertEqual(result.status_code,200,result.data)
        self.assertEqual([item['id'] for item in result.data],[field.pk for field in self.fields])
        registration.refresh_from_db(); self.assertEqual(registration.form_snapshot,before)
        self.assertEqual(registration.answers['accept'],True)

    def test_removing_referenced_rules_requires_explicit_rebinding(self):
        self.as_staff()
        fields=[dict(FormFieldSerializer(field).data) for field in self.fields if field.key!='rules']
        result=self.client.put(reverse('program-form-fields',args=[self.program.pk]),{'fields':fields,'deleted_ids':[self.fields[5].pk]})
        self.assertEqual(result.status_code,400)
        self.assertTrue(FormField.objects.filter(pk=self.fields[5].pk).exists())

    def test_member_registration_and_duplicate_and_capacity_unchanged(self):
        self.as_user(); self.program.capacity=1; self.program.save()
        self.assertEqual(self.post().status_code,201)
        self.assertEqual(self.post().status_code,400)
        self.as_guest(); self.assertEqual(self.post().status_code,400)
        self.assertEqual(Registration.objects.count(),1)

    def test_configured_limits_and_legacy_boolean_false(self):
        from registrations.validation import validate_answers
        from rest_framework.exceptions import ValidationError
        cases=[('text',{'min_length':3,'max_length':5},'ab','abcd'),
               ('date',{'min_date':'2026-01-01','max_date':'2026-12-31'},'2025-01-01','2026-06-10'),
               ('decimal',{'min':'1.5','max':'3.5'},'4.1','2.5'),
               ('multiselect',{'min_choices':2,'max_choices':2},['a'],['a','b'])]
        for kind,rules,invalid,valid in cases:
            field=FormField(key='sample',label='Sample',kind=kind,validation=rules,choices=['a','b'] if kind=='multiselect' else [])
            with self.assertRaises(ValidationError): validate_answers([field],{'sample':invalid},{})
            self.assertIn('sample',validate_answers([field],{'sample':valid},{}))
        field=FormField(key='boolean',label='Boolean',kind='boolean',required=True)
        self.assertIs(validate_answers([field],{'boolean':False},{})['boolean'],False)

    def test_bad_definition_limits_are_rejected_without_changes(self):
        self.as_staff()
        for rules in [{'min':20,'max':10},{'min':'NaN'},{'min_date':'bad'},{'min':True}]:
            fields=[dict(FormFieldSerializer(field).data) for field in self.fields]
            fields[1]['validation']=rules
            result=self.client.put(reverse('program-form-fields',args=[self.program.pk]),{'fields':fields})
            self.assertEqual(result.status_code,400)
        self.assertEqual(self.program.fields.count(),len(self.fields))

    def test_unseen_rules_cannot_be_recorded_as_accepted(self):
        version=self.payload()['form_revision']
        FormField.objects.filter(key='rules',program=self.program).update(content='قوانین تازه')
        self.assertEqual(self.post(form_revision=version).status_code,400)
        self.assertFalse(Registration.objects.exists())
        self.assertEqual(self.post().status_code,201)
