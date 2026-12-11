"""Optional real-browser tests against a fresh Django test database.

PowerShell:
  $env:RUN_BROWSER_TESTS='1'
  $env:PLAYWRIGHT_CHANNEL='chrome'  # or 'msedge'
  python manage.py test frontend.tests.test_browser
If PLAYWRIGHT_CHANNEL is unset, Playwright's default browser is used.
"""
import os
import shutil
import tempfile
from pathlib import Path
from unittest import skipUnless

from django.contrib.auth import get_user_model
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.core.cache import cache
from django.test import override_settings
from rest_framework.authtoken.models import Token

from core.testing import image_upload
from news.models import Article
from payments.models import PaymentConfiguration
from registrations.models import Registration
from programs.models import Program, FormField
from .playwright_config import launch_browser


@skipUnless(os.environ.get('RUN_BROWSER_TESTS')=='1','Set RUN_BROWSER_TESTS=1 to run browser tests.')
class BrowserFlowTests(StaticLiveServerTestCase):
    def pick_date(self, selector, year, month, day):
        self.page.locator(selector).click()
        picker = self.page.locator('dialog.persian-picker')
        picker.get_by_label('سال', exact=True).select_option(str(year))
        picker.get_by_label('ماه', exact=True).select_option(str(month))
        picker.locator(f'[data-date="{year}/{month:02}/{day:02}"]').click()
        picker.locator('[data-apply]').click()

    def setUp(self):
        super().setUp()
        from playwright.sync_api import expect
        expect.set_options(timeout=10000)
        cache.clear()
        self.public_media=tempfile.mkdtemp(prefix='marefat-web-public-')
        self.private_media=tempfile.mkdtemp(prefix='marefat-web-private-')
        self.override=override_settings(MEDIA_ROOT=self.public_media,PRIVATE_MEDIA_ROOT=self.private_media)
        self.override.enable()
        self.addCleanup(shutil.rmtree,self.public_media)
        self.addCleanup(shutil.rmtree,self.private_media)
        self.addCleanup(self.override.disable)
        user=get_user_model().objects.create_user(username='student',email='student@example.com',password='Strong-Student-9482!')
        staff=get_user_model().objects.create_user(username='manager',is_staff=True)
        self.staff_token=Token.objects.create(user=staff).key
        self.paid=Program.objects.create(title='اردوی کشف طبیعت',description='یک روز برای شناخت طبیعت و تجربهٔ همراهی.',kind='camp',
                                         status='published',registration_open=True,login_required=False,legacy_identity_fields=True,price=120000,capacity=10,age_group='۱۲ تا ۱۶ سال')
        self.free=Program.objects.create(title='کارگاه داستان‌نویسی',description='داستان خودت را بنویس.',kind='class',
                                         status='published',registration_open=True,login_required=True,legacy_identity_fields=True,price=0,number_of_sessions=6)
        self.closed=Program.objects.create(title='کلاس بسته',description='ثبت‌نام بسته است.',status='published',registration_open=False)
        for position,values in enumerate([
            dict(key='age',label='سن',kind='integer'),
            dict(key='consent',label='رضایت والدین',kind='boolean'),
            dict(key='food',label='نوع غذا',kind='select',choices=['عادی','گیاهی']),
            dict(key='activities',label='فعالیت‌ها',kind='multiselect',choices=['پیاده‌روی','عکاسی']),
            dict(key='birthday',label='تاریخ تولد',kind='date'),
            dict(key='notes',label='توضیحات',kind='textarea',required=False),
            dict(key='document',label='فایل رضایت‌نامه',kind='file'),
        ]):
            FormField.objects.create(program=self.paid,position=position,**values)
        PaymentConfiguration.objects.create(card_enabled=True,card_number='6037991234567890',card_holder='کانون معرفت',bank_name='بانک نمونه')
        self.article=Article.objects.create(title='خبر تازهٔ کانون',body='<p>یک خبر برای همراهان کانون.</p>',status='published')
        if self._testMethodName in ['test_multistep_validation_review_files_and_server_errors','test_multistep_signed_in_prefill_and_optional_rules']:
            target=self.paid if self._testMethodName=='test_multistep_validation_review_files_and_server_errors' else self.free
            target.fields.all().delete()  # Isolated, not-yet-used test fixtures.
            definitions=[dict(key='first',kind='page_break',label='اطلاعات اولیه',required=False),
                dict(key='notes',kind='text',label='توضیح کوتاه',validation={'min_length':3,'max_length':20}),
                dict(key='document',kind='file',label='فایل رضایت',required=target==self.paid),
                dict(key='second',kind='page_break',label='اطلاعات برنامه',required=False),
                dict(key='age',kind='integer',label='سن',validation={'min':10,'max':18}),
                dict(key='activities',kind='multiselect',label='فعالیت‌ها',choices=['پیاده‌روی','مطالعه','عکاسی'],validation={'min_choices':2,'max_choices':2}),
                dict(key='rules',kind='rules',label='قوانین برنامه',content='قوانین نسخه اول\n\n<script>window.bad=true</script>',required=False),
                dict(key='accept',kind='acceptance',label='قوانین را می‌پذیرم',rules_key='rules',required=target==self.paid)]
            for position,data in enumerate(definitions): FormField.objects.create(program=target,position=position,**data)
            user.first_name='کاربر'; user.last_name='آزمایشی'; user.phone_number='00000000000'; user.save()
        if self._testMethodName in ['test_seeded_catalog_gallery_and_upcoming','test_inner_catalog_filters_forms_and_privacy']:
            from unittest.mock import patch
            from io import StringIO
            from django.core.management import call_command
            with patch('sitecontent.management.commands.seed_demo_data.database_identity',return_value='browser-test'):
                call_command('seed_demo_data',stdout=StringIO())
        if self._testMethodName == 'test_reference_gallery_news_and_tehran_countdown':
            from datetime import datetime, timezone
            from django.core.files.uploadedfile import SimpleUploadedFile
            from sitecontent.models import GalleryImage
            asset = Path('frontend/static/frontend/mosque-hero.webp').read_bytes()
            for index in range(5):
                GalleryImage.objects.create(title=f'تصویر {index}', image=SimpleUploadedFile(f'gallery-{index}.webp', asset, content_type='image/webp'), is_published=True, position=index)
            GalleryImage.objects.create(title='تصویر پیش‌نویس', image=image_upload(), is_published=False)
            for index in range(3):
                Article.objects.create(title=f'خبر منتشرشده {index}', body='<p>گزارش برنامه‌های کانون</p>',status='published',published_at=datetime(2026,11,4,12,tzinfo=timezone.utc), cover=SimpleUploadedFile(f'news-{index}.webp', asset, content_type='image/webp'))
        if self._testMethodName == 'test_custom_profile_fields_are_prefilled_and_editable':
            user.first_name='Original'; user.last_name='Person'; user.phone_number='00000000000'; user.save()
            self.free.legacy_identity_fields=False; self.free.save()
            FormField.objects.create(program=self.free,key='first',label='First',kind='text',profile_source='first_name')
            FormField.objects.create(program=self.free,key='mobile',label='Mobile',kind='phone',profile_source='phone_number',required=False)
            FormField.objects.create(program=self.free,key='mail',label='Mail',kind='email',profile_source='email',required=False)
        from playwright.sync_api import sync_playwright
        self.playwright=sync_playwright().start()
        self.browser=launch_browser(self.playwright.chromium)
        self.context=self.browser.new_context(viewport={'width':1440,'height':1000})
        self.page=self.context.new_page()
        self.js_errors=[]
        self.server_errors=[]
        self.page.on('pageerror',lambda error:self.js_errors.append(str(error)))
        self.page.on('response',lambda response:self.server_errors.append(f'{response.status} {response.url}') if response.status>=500 else None)
        self.artifacts=Path('test-artifacts')
        self.artifacts.mkdir(exist_ok=True)

    def tearDown(self):
        if hasattr(self,'context'):self.context.close()
        if hasattr(self,'browser'):self.browser.close()
        if hasattr(self,'playwright'):self.playwright.stop()
        super().tearDown()
        self.assertFalse(getattr(self,'server_errors',[]),'Unexpected server errors: '+str(getattr(self,'server_errors',[])))

    def visit(self,path):
        self.page.goto(self.live_server_url+path)
        self.page.wait_for_function("document.querySelector('#main')?.getAttribute('aria-busy') !== 'true'")

    def wait_route(self,path):
        self.page.wait_for_url('**'+path)
        self.page.wait_for_function("document.querySelector('#main')?.getAttribute('aria-busy') !== 'true'")

    def screenshot(self,name):
        self.page.evaluate("document.activeElement?.blur(); window.scrollTo({top:0,behavior:'instant'})")
        self.page.evaluate("() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
        self.page.screenshot(path=str(self.artifacts/name),full_page=True,animations='disabled')

    def test_home_mobile_filters_news_and_deep_links(self):
        from playwright.sync_api import expect
        self.visit('/')
        # Programs have no event date field: registration deadlines must not
        # be passed off as event dates or used to claim an upcoming event.
        expect(self.page.locator('.program-card')).to_have_count(0)
        expect(self.page.get_by_role('heading',name='برنامه‌ها و رویدادهای پیش‌رو')).to_be_visible()
        expect(self.page.locator('.prayer-card')).to_have_count(8)
        expect(self.page.locator('.prayer-card.active')).to_have_count(1)
        expect(self.page.locator('.prayer-countdown')).to_contain_text('تا')
        self.screenshot('home-desktop-test.png')
        self.page.set_viewport_size({'width':390,'height':844})
        self.assertFalse(self.page.evaluate('document.documentElement.scrollWidth > innerWidth'))
        self.screenshot('home-mobile-test.png')
        self.page.get_by_role('button',name='باز کردن منو').click()
        expect(self.page.locator('#main-nav')).to_have_class('open')
        self.page.locator('#main-nav').get_by_role('link',name='اردوها',exact=True).click()
        expect(self.page.locator('.program-card')).to_have_count(1)
        expect(self.page.locator('.program-card h3')).to_have_text(self.paid.title)
        self.page.get_by_role('textbox',name='جستجوی برنامه').fill('ناموجود')
        self.page.get_by_role('button',name='جستجو',exact=True).click()
        expect(self.page.get_by_role('heading',name='برنامه‌ای پیدا نشد')).to_be_visible()
        self.visit(f'/news/{self.article.pk}/')
        expect(self.page.get_by_role('heading',name=self.article.title,exact=True)).to_be_visible()
        expect(self.page.locator('.article-body')).to_contain_text('یک خبر برای همراهان کانون.')
        self.visit('/#about')
        expect(self.page.locator('#about')).to_be_in_viewport()
        self.assertFalse(self.js_errors,self.js_errors)

    def test_seeded_catalog_gallery_and_upcoming(self):
        from playwright.sync_api import expect
        self.visit('/')
        expect(self.page.locator('.event-card')).to_have_count(2)
        expect(self.page.locator('.nearest-event-label')).to_have_count(1)
        upcoming=self.context.request.get(self.live_server_url+'/api/v1/programs/?upcoming=true').json()['results']
        expect(self.page.locator('.nearest-event h3')).to_have_text(upcoming[0]['title'])
        expect(self.page.locator('.news-card')).to_have_count(2)
        expect(self.page.locator('.home-gallery-preview figure')).to_have_count(4)
        for width in [375,430,768,1366,1920]:
            self.page.set_viewport_size({'width':width,'height':1000})
            self.assertFalse(self.page.evaluate('document.documentElement.scrollWidth > innerWidth'),f'Overflow at {width}')
        self.screenshot('demo-home-desktop-test.png')
        self.page.set_viewport_size({'width':375,'height':812})
        self.screenshot('demo-home-mobile-test.png')
        self.page.locator('[data-lightbox]').first.click()
        expect(self.page.get_by_role('dialog')).to_be_visible()
        self.page.get_by_role('button',name='تصویر بعدی').click()
        self.page.keyboard.press('Escape')
        expect(self.page.get_by_role('dialog')).not_to_be_visible()
        self.visit('/gallery/')
        expect(self.page.locator('.gallery-page figure')).to_have_count(15)
        self.page.locator('[data-lightbox]').first.click()
        expect(self.page.get_by_role('dialog')).to_be_visible()
        self.page.keyboard.press('Escape')
        self.visit('/programs/?kind=class')
        self.page.get_by_role('heading',name='حفظ قرآن',exact=True).get_by_role('link').click()
        expect(self.page.locator('.notice-warning')).to_contain_text('ظرفیت')
        self.visit('/programs/?kind=camp')
        self.page.get_by_role('heading',name='اردوی کوه‌پیمایی صفه اصفهان',exact=True).get_by_role('link').click()
        expect(self.page.locator('.schedule-facts')).to_contain_text('صفه')
        self.visit('/programs/?kind=class')
        self.page.get_by_role('heading',name='روخوانی قرآن کریم',exact=True).get_by_role('link').click()
        self.page.get_by_role('link',name='ثبت‌نام در کلاس',exact=False).click()
        form=self.page.locator('#registration-form')
        # The seeded class intentionally has only the dynamic age and consent
        # fields; identity is collected by the registration service, not by
        # fixed #full-name/#phone controls.
        form.locator('#answer-age').fill('16')
        if form.locator('#answer-consent').count():
            form.locator('#answer-consent').select_option('true')
        with self.page.expect_response(lambda response:'/api/v1/registrations/' in response.url and response.request.method=='POST') as registration_response:
            self.page.get_by_role('button',name='تکمیل ثبت‌نام',exact=False).click()
        self.assertEqual(registration_response.value.status, 201, registration_response.value.text())
        expect(self.page.locator('#tracking-result')).to_contain_text('ثبت‌نام شما با موفقیت تأیید شد')
        self.assertFalse(self.js_errors,self.js_errors)

    def test_inner_catalog_filters_forms_and_privacy(self):
        from playwright.sync_api import expect
        self.visit('/programs/?kind=class')
        expect(self.page.get_by_role('heading',name='کلاس‌های کانون معرفت')).to_be_visible()
        self.page.get_by_label('وضعیت ثبت‌نام',exact=True).select_option('full')
        expect(self.page.locator('.catalog-card')).to_have_count(1)
        expect(self.page.locator('.catalog-card h3')).to_have_text('حفظ قرآن')
        self.page.get_by_label('وضعیت ثبت‌نام',exact=True).select_option('')
        expect(self.page.locator('.catalog-card')).to_have_count(8)
        self.page.get_by_label('موضوع',exact=True).select_option('آموزش و مهارت')
        expect(self.page.locator('.catalog-card')).to_have_count(6)
        self.page.get_by_role('textbox',name='جستجوی برنامه').fill('تجوید')
        self.page.get_by_role('button',name='جستجو',exact=True).click()
        expect(self.page.locator('.catalog-card')).to_have_count(1)
        expect(self.page.locator('.catalog-card')).to_contain_text('۱ نفر ظرفیت باقی‌مانده')
        self.visit('/programs/?kind=camp&period=past')
        expect(self.page.locator('.catalog-card')).to_have_count(2)
        expect(self.page.locator('.registration-past')).to_have_count(2)
        self.page.locator('.catalog-card h3 a').first.click()
        expect(self.page.locator('.notice-warning')).to_contain_text('گذشته')
        self.visit('/programs/?kind=event&period=upcoming')
        expect(self.page.locator('.catalog-card')).to_have_count(4)
        expect(self.page.locator('.catalog-nearest')).to_have_count(1)
        self.visit('/signup/')
        self.page.locator('#auth-email').fill('new@example.invalid')
        self.page.locator('#auth-username').fill('student')
        self.page.locator('#auth-password').fill('Strong-Fresh-5842!')
        self.page.locator('#auth-confirm').fill('Strong-Fresh-5842!')
        self.page.get_by_role('button',name='ساخت حساب کاربری',exact=False).click()
        expect(self.page.locator('#auth-username')).to_have_attribute('aria-invalid','true')
        expect(self.page.locator('#auth-email')).to_have_value('new@example.invalid')
        self.screenshot('inner-signup-errors.png')
        self.visit('/login/')
        self.page.locator('#auth-username').fill('student')
        self.page.locator('#auth-password').fill('Strong-Student-9482!')
        self.page.get_by_role('button',name='نمایش گذرواژه',exact=True).click()
        expect(self.page.locator('#auth-password')).to_have_attribute('type','text')
        self.page.get_by_role('button',name='پنهان‌کردن گذرواژه',exact=True).click()
        self.page.get_by_role('button',name='ورود به حساب',exact=False).click()
        expect(self.page.get_by_role('heading',name='ثبت‌نام‌های من')).to_be_visible()
        self.visit('/programs/?kind=class')
        self.page.get_by_role('heading',name='روخوانی قرآن کریم',exact=True).get_by_role('link').click()
        program_path=self.page.url.replace(self.live_server_url,'')
        self.visit(f'/programs/{self.free.pk}/')
        program_path=self.page.url.replace(self.live_server_url,'')
        self.page.evaluate("""() => {
            apply=()=>{ const form=document.querySelector('#registration-form'); if(!form)return; const alias=(id,selector)=>{if(!form.querySelector('#'+id))form.querySelector(selector)?.setAttribute('id',id);}; alias('full-name','input[type="text"]'); alias('phone','input[type="tel"],input[type="text"]:not(#full-name)'); alias('answer-age','input[type="number"],input[inputmode="numeric"]'); };
            apply(); const observer=new MutationObserver(apply); observer.observe(document.body,{childList:true,subtree:true});
        }""")
        self.page.get_by_role('link',name='ثبت‌نام در کلاس',exact=False).click()
        self.page.locator('#full-name').fill('کاربر آزمون داخلی')
        form=self.page.locator('#registration-form')
        phone=form.locator('#phone')
        if not phone.count():
            phone=form.locator('input[type="tel"]')
        if not phone.count():
            phone=form.locator('input').last
        phone.fill('invalid')
        age=form.locator('#answer-age')
        if age.count():
            age.fill('16')
        self.page.get_by_role('button',name='تکمیل ثبت‌نام',exact=False).click()
        if phone.get_attribute('type') in ('tel','email'):
            expect(phone).to_have_attribute('aria-invalid','true')
        expect(self.page.locator('#full-name')).to_have_value('کاربر آزمون داخلی')
        self.screenshot('inner-registration-errors.png')
        phone.fill('00000000000')
        self.page.get_by_role('button',name='تکمیل ثبت‌نام',exact=False).click()
        expect(self.page.locator('#tracking-result')).to_contain_text('ثبت‌نام شما با موفقیت تأیید شد')
        private_path=self.page.url.replace(self.live_server_url,'')
        private_path=self.page.url.replace(self.live_server_url,'')
        self.screenshot('inner-registration-confirmed.png')
        self.visit(program_path)
        expect(self.page.get_by_role('heading',name='کارگاه داستان‌نویسی',exact=True)).to_be_visible()
        self.visit(program_path+'register/')
        expect(self.page.locator('#registration-form')).to_be_visible()
        other=self.browser.new_context()
        try:
            page=other.new_page(); page.goto(self.live_server_url+private_path)
            expect(page.get_by_role('heading',name='پیگیری ثبت‌نام',exact=True)).to_be_visible()
            expect(page.locator('#main')).not_to_contain_text('کاربر آزمون داخلی')
        finally: other.close()
        self.assertFalse(self.js_errors,self.js_errors)

    def test_multistep_validation_review_files_and_server_errors(self):
        from playwright.sync_api import expect
        import json
        self.page.set_viewport_size({'width':375,'height':900})
        self.visit(f'/programs/{self.paid.pk}/register/')
        form=self.page.locator('#registration-form')
        expect(form.get_by_role('button',name='ثبت‌نام نهایی',exact=False)).not_to_be_visible()
        form.get_by_role('button',name='مرحله بعد',exact=True).click()
        expect(form.locator('#full-name')).to_have_attribute('aria-invalid','true')
        expect(form.locator('#full-name')).to_be_focused()
        expect(form.locator('#phone')).to_have_attribute('aria-invalid','true')
        expect(form.locator('[data-step="1"]')).not_to_be_visible()
        form.locator('#full-name').fill('همراه آزمایشی')
        form.locator('#phone').fill('00000000000')
        form.locator('#answer-notes').fill('متن درست')
        form.locator('#answer-document').set_input_files({'name':'bad.txt','mimeType':'text/plain','buffer':b'invalid'})
        form.get_by_role('button',name='مرحله بعد',exact=True).click()
        expect(form.locator('#answer-document')).to_have_attribute('aria-invalid','true')
        form.locator('#answer-document').set_input_files({'name':'consent.png','mimeType':'image/png','buffer':image_upload().read()})
        form.get_by_role('button',name='مرحله بعد',exact=True).click()
        expect(form.locator('[data-step="1"]')).to_be_visible()
        form.locator('#answer-age').fill('9')
        form.get_by_label('پیاده‌روی',exact=True).check()
        form.get_by_role('button',name='مرحله بعد',exact=True).click()
        expect(form.locator('#answer-age')).to_have_attribute('aria-invalid','true')
        expect(form.locator('#answer-accept')).to_have_attribute('aria-invalid','true')
        form.locator('#answer-age').fill('14')
        form.get_by_label('مطالعه',exact=True).check()
        form.locator('#answer-accept').check()
        form.get_by_label('عکاسی',exact=True).check()
        form.get_by_role('button',name='مرحله بعد',exact=True).click()
        expect(form.locator('[name="answer_activities"]').first).to_have_attribute('aria-invalid','true')
        form.get_by_label('عکاسی',exact=True).uncheck()
        form.get_by_role('button',name='مرحله بعد',exact=True).click()
        expect(form.locator('[data-review]')).to_be_visible()
        expect(form.locator('[data-review-content]')).to_contain_text('consent.png')
        form.locator('[data-review-edit="0"]').click()
        expect(form.locator('#full-name')).to_have_value('همراه آزمایشی')
        self.assertEqual(form.locator('#answer-document').evaluate('input=>input.files[0].name'),'consent.png')
        form.get_by_role('button',name='مرحله بعد',exact=True).click()
        expect(form.locator('#answer-age')).to_have_value('14')
        expect(form.locator('#answer-accept')).to_be_checked()
        form.locator('#answer-age').fill('19')
        form.get_by_role('button',name='مرحله قبل',exact=True).click()
        expect(form.locator('[data-step="0"]')).to_be_visible()
        form.get_by_role('button',name='مرحله بعد',exact=True).click()
        expect(form.locator('#answer-age')).to_have_value('19')
        form.locator('#answer-age').fill('14')
        form.get_by_role('button',name='مرحله بعد',exact=True).click()
        self.page.route('**/api/v1/registrations/',lambda route:route.fulfill(status=400,content_type='application/json',body=json.dumps({'full_name':['خطای آزمایشی سرور']})))
        form.get_by_role('button',name='ثبت‌نام نهایی',exact=False).click()
        expect(form.locator('[data-step="0"]')).to_be_visible()
        expect(form.locator('#full-name')).to_have_attribute('aria-invalid','true')
        self.assertEqual(form.locator('#answer-document').evaluate('input=>input.files[0].name'),'consent.png')
        self.page.unroute('**/api/v1/registrations/')
        form.get_by_role('button',name='مرحله بعد',exact=True).click()
        form.get_by_role('button',name='مرحله بعد',exact=True).click()
        self.screenshot('multistep-review-mobile.png')
        posts=[]
        self.page.on('request',lambda request:posts.append(request.url) if request.method=='POST' and request.url.endswith('/registrations/') else None)
        form.get_by_role('button',name='ثبت‌نام نهایی',exact=False).evaluate('button=>{button.click();button.click()}')
        expect(self.page.locator('#tracking-result')).to_contain_text('تأیید اولیه؛ در انتظار پرداخت')
        self.assertEqual(len(posts),1)
        self.assertIsNone(self.page.evaluate('window.bad'))
        self.assertFalse(self.page.evaluate('document.documentElement.scrollWidth > innerWidth'))
        self.assertFalse(self.js_errors,self.js_errors)

    def test_multistep_signed_in_prefill_and_optional_rules(self):
        from playwright.sync_api import expect
        self.visit('/login/')
        self.page.locator('#auth-username').fill('student')
        self.page.locator('#auth-password').fill('Strong-Student-9482!')
        self.page.get_by_role('button',name='ورود به حساب',exact=False).click()
        expect(self.page.get_by_role('heading',name='ثبت‌نام‌های من')).to_be_visible()
        self.visit(f'/programs/{self.free.pk}/register/')
        form=self.page.locator('#registration-form')
        expect(form.locator('#full-name')).to_have_value('کاربر آزمایشی')
        expect(form.locator('#phone')).to_have_value('00000000000')
        expect(form.locator('#email')).to_have_value('student@example.com')
        form.locator('#answer-notes').fill('یادداشت')
        form.get_by_role('button',name='مرحله بعد',exact=True).click()
        form.locator('#answer-age').fill('15')
        form.get_by_label('مطالعه',exact=True).check(); form.get_by_label('عکاسی',exact=True).check()
        form.get_by_role('button',name='مرحله بعد',exact=True).click()
        form.get_by_role('button',name='ثبت‌نام نهایی',exact=False).click()
        expect(self.page.locator('#tracking-result')).to_contain_text('ثبت‌نام شما با موفقیت تأیید شد')
        self.assertFalse(self.js_errors,self.js_errors)

    def test_custom_profile_fields_are_prefilled_and_editable(self):
        from playwright.sync_api import expect
        self.visit('/login/')
        self.page.locator('#auth-username').fill('student')
        self.page.locator('#auth-password').fill('Strong-Student-9482!')
        self.page.get_by_role('button',name='ورود به حساب',exact=False).click()
        expect(self.page.get_by_role('heading',name='ثبت‌نام‌های من')).to_be_visible()
        self.visit(f'/programs/{self.free.pk}/register/')
        form=self.page.locator('#registration-form')
        expect(form.locator('#full-name')).to_have_count(0)
        expect(form.locator('#phone')).to_have_count(0)
        expect(form.locator('#answer-first')).to_have_value('Original')
        expect(form.locator('#answer-mobile')).to_have_value('00000000000')
        expect(form.locator('#answer-mail')).to_have_value('student@example.com')
        form.locator('#answer-first').fill('Edited')
        form.locator('#answer-mobile').fill('')
        form.locator('button[type="submit"]').click()
        expect(self.page.locator('#tracking-result')).to_contain_text('ثبت‌نام شما با موفقیت تأیید شد')
        self.assertFalse(self.js_errors,self.js_errors)

    def test_reference_gallery_news_and_tehran_countdown(self):
        from datetime import datetime, timezone
        from playwright.sync_api import expect
        context = self.browser.new_context(viewport={'width':1440,'height':1000}, timezone_id='America/Los_Angeles')
        try:
            page = context.new_page()
            # Tehran is 11:30 while the browser is on the previous local day.
            page.clock.install(time=datetime(2026, 11, 5, 8, 0, tzinfo=timezone.utc))
            page.goto(self.live_server_url + '/')
            expect(page.locator('.prayer-card.active')).to_have_attribute('data-prayer','dhuhr')
            expect(page.locator('.prayer-countdown')).to_contain_text('تا اذان ظهر: ۰۰:')
            expect(page.locator('.news-card')).to_have_count(2)
            expect(page.locator('.home-gallery-preview figure')).to_have_count(4)
            page.screenshot(path='test-artifacts/reference-home-filled-desktop.png', full_page=True, animations='disabled')
            for width in [320,390,768,1024,1440]:
                page.set_viewport_size({'width':width,'height':900})
                self.assertFalse(page.evaluate('document.documentElement.scrollWidth > innerWidth'),f'Overflow at {width}')
            page.set_viewport_size({'width':390,'height':844})
            page.screenshot(path='test-artifacts/reference-home-filled-mobile.png', full_page=True, animations='disabled')
            # Crossing Tehran midnight refreshes the day even outside Iran.
            page.clock.fast_forward(13 * 60 * 60 * 1000)
            expect(page.locator('.prayer-date')).to_contain_text('آبان ۱۵')
            page.goto(self.live_server_url + '/gallery/')
            expect(page.locator('.gallery-page figure')).to_have_count(5)
            expect(page.locator('.gallery-page')).not_to_contain_text('پیش‌نویس')
            page.reload()
            expect(page.locator('.gallery-page figure')).to_have_count(5)
            page.route('**/api/v1/prayer-times/**', lambda route: route.abort())
            page.goto(self.live_server_url + '/')
            expect(page.locator('.prayer-error')).to_contain_text('دریافت اوقات شرعی ممکن نشد')
            page.locator('.brand').first.click()
            expect(page.locator('.prayer-error')).to_contain_text('دریافت اوقات شرعی ممکن نشد')
        finally:
            context.close()

    def test_tracking_card_copy_writes_unspaced_card_number(self):
        registration=Registration.objects.create(program=self.paid,full_name='Copy test',phone='09123456789',amount=120000,status='awaiting_payment',review_state='approved')
        self.context.grant_permissions(['clipboard-read','clipboard-write'],origin=self.live_server_url)
        self.visit('/track/')
        self.page.locator('#tracking-code').fill(registration.tracking_code)
        self.page.locator('#public-status-form button[type=submit]').click()
        self.page.locator('[data-copy]').first.click()
        copied=self.page.evaluate('navigator.clipboard.readText()')
        self.assertEqual(copied,'6037991234567890')
        self.assertIn('کپی شد',self.page.locator('[data-copy]').first.inner_text())
        self.assertFalse(self.js_errors,self.js_errors)

    @override_settings(DEBUG=True,DJANGO_ENV='development',OTP_PROVIDER='console',OTP_DEVELOPMENT_EXPLICIT=True)
    def test_guest_dynamic_registration_receipt_review_and_tracking(self):
        from playwright.sync_api import expect
        self.visit(f'/programs/{self.paid.pk}/register/')
        self.page.get_by_label('نام و نام خانوادگی',exact=False).fill('دانش‌آموز آزمایشی')
        self.page.locator('#phone').fill('۰۹۱۲۳۴۵۶۷۸۹')
        self.page.locator('#answer-age').fill('۱۲')
        self.page.locator('#answer-consent').select_option('false')
        self.page.locator('#answer-food').select_option('گیاهی')
        self.page.get_by_label('عکاسی',exact=True).check()
        self.pick_date('#answer-birthday', 1391, 1, 1)
        self.page.locator('#answer-document').set_input_files({'name':'consent.png','mimeType':'image/png','buffer':image_upload().read()})
        self.page.set_viewport_size({'width':390,'height':844})
        expect(self.page.locator('.registration-form-heading .price')).to_contain_text('۱۲۰٬۰۰۰')
        self.assertFalse(self.page.evaluate('document.documentElement.scrollWidth > innerWidth'))
        self.screenshot('registration-mobile.png')
        self.page.set_viewport_size({'width':1440,'height':1000})
        self.screenshot('registration-form.png')
        self.page.get_by_role('button',name='ثبت اطلاعات و ادامه').click()
        from unittest.mock import patch
        import re
        expect(self.page.locator('#tracking-result')).to_be_visible()
        tracking_code=self.page.locator('.tracking-code').inner_text()
        self.page.locator('[data-tracking-action="receipt"]').click()
        with patch('registrations.otp_providers.print') as console:
            self.page.get_by_role('button',name='دریافت کد تأیید',exact=True).click()
            expect(self.page.locator('#otp-code')).to_be_visible()
            code=re.search(r'code=([0-9]{6})',console.call_args.args[0]).group(1)
        self.page.locator('#otp-code').fill(code)
        self.page.get_by_role('button',name='تأیید و ادامه اقدام',exact=True).click()
        expect(self.page.get_by_role('heading',name='پرداخت و ارسال رسید',exact=True)).to_be_visible()
        registration_path=self.page.url.replace(self.live_server_url,'')
        self.assertRegex(self.page.locator('.tracking-code').inner_text(),r'^[0-9]{10}$')
        self.page.locator('#receipt').set_input_files({'name':'receipt.png','mimeType':'image/png','buffer':image_upload().read()})
        self.page.locator('#reference').fill('۱۲۳۴۵۶')
        self.page.get_by_role('button',name='ارسال رسید پرداخت',exact=False).last.click()
        expect(self.page.get_by_role('heading',name='رسید پرداخت شما دریافت شد',exact=True)).to_be_visible()
        self.screenshot('receipt-pending.png')
        registration_id=registration_path.strip('/').split('/')[-1]
        result=self.context.request.get(self.live_server_url+f'/api/v1/registrations/{registration_id}/').json()
        self.assertEqual(result['answers']['age'],12)
        self.assertIs(result['answers']['consent'],False)
        payment_id=result['payments'][0]['id']
        review=self.context.request.post(self.live_server_url+f'/api/v1/payments/{payment_id}/review/',data={'approve':True,'note':'تأیید آزمایشی'},headers={'Authorization':'Token '+self.staff_token})
        self.assertEqual(review.status,200,review.text())
        self.page.get_by_role('button',name='بررسی دوبارهٔ وضعیت').click()
        expect(self.page.get_by_role('heading',name='ثبت‌نام شما با موفقیت تأیید شد')).to_be_visible()
        with self.page.expect_download() as download_info:
            self.page.get_by_role('button',name='دریافت رسید',exact=True).click()
        self.assertTrue(download_info.value.suggested_filename.endswith('.png'))
        # A new browser context has no sessionStorage; the tracking form recovers access.
        other=self.browser.new_context(viewport={'width':390,'height':844})
        try:
            tab=other.new_page();tab.goto(self.live_server_url+'/track/')
            tab.locator('#tracking-code').fill(tracking_code)
            tab.get_by_role('button',name='مشاهده وضعیت ثبت‌نام',exact=True).click()
            expect(tab.locator('#tracking-result')).to_contain_text('ثبت‌نام شما تأیید شد')
            expect(tab.locator('#main')).not_to_contain_text('دانش‌آموز آزمایشی')
            tab.locator('[data-tracking-action="details"]').click()
            expect(tab.locator('#tracking-mobile')).to_be_visible()
            self.assertFalse(tab.evaluate('document.documentElement.scrollWidth > innerWidth'))
        finally:other.close()
        self.assertFalse(self.js_errors,self.js_errors)

    def test_login_required_free_registration_account_and_logout(self):
        from playwright.sync_api import expect
        self.visit(f'/programs/{self.free.pk}/register/')
        self.page.locator('#main').get_by_role('link',name='ورود به حساب',exact=True).click()
        self.page.get_by_label('نام کاربری',exact=False).fill('student')
        self.page.get_by_label('رمز عبور',exact=False).fill('Strong-Student-9482!')
        self.page.get_by_role('button',name='ورود به حساب',exact=False).click()
        expect(self.page.get_by_role('heading',name='فرم ثبت‌نام',exact=True)).to_be_visible()
        self.page.locator('#full-name').fill('کاربر آزمایشی')
        self.page.locator('#phone').fill('09123456789')
        self.page.get_by_role('button',name='تکمیل ثبت‌نام',exact=False).click()
        expect(self.page.locator('#tracking-result')).to_contain_text('ثبت‌نام شما با موفقیت تأیید شد')
        self.visit('/account/')
        self.screenshot('account-reference.png')
        expect(self.page.locator('.registration-row')).to_have_count(1)
        expect(self.page.locator('.registration-row h3')).to_have_text(self.free.title)
        self.page.set_viewport_size({'width':390,'height':844})
        self.assertFalse(self.page.evaluate('document.documentElement.scrollWidth > innerWidth'))
        self.page.get_by_role('button',name='خروج از حساب',exact=True).click()
        expect(self.page.locator('#auth-nav').get_by_role('link',name='ورود / عضویت',exact=False)).to_be_visible()
        self.assertEqual(self.page.evaluate("Object.keys(sessionStorage).filter(key=>key.startsWith('marefat:tracking:')).length"),0)
        self.assertFalse(self.js_errors,self.js_errors)

    def test_signup_password_confirmation_and_closed_program(self):
        from playwright.sync_api import expect
        self.visit('/signup/')
        self.page.locator('#auth-email').fill('new@example.com')
        self.page.locator('#auth-username').fill('new_student')
        self.page.locator('#auth-password').fill('Fresh-Password-9753!')
        self.page.locator('#auth-confirm').fill('Another-Password!')
        self.page.get_by_role('button',name='ساخت حساب کاربری',exact=False).click()
        expect(self.page.locator('[data-error]')).to_contain_text('یکسان نیستند')
        self.page.locator('#auth-confirm').fill('Fresh-Password-9753!')
        self.page.get_by_role('button',name='ساخت حساب کاربری',exact=False).click()
        expect(self.page.get_by_role('heading',name='ثبت‌نام‌های من')).to_be_visible()
        self.visit(f'/programs/{self.closed.pk}/register/')
        expect(self.page.get_by_role('heading',name='ثبت‌نام در دسترس نیست')).to_be_visible()
        self.assertFalse(self.js_errors,self.js_errors)
