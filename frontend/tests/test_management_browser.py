import os
import shutil
import tempfile
import re
from pathlib import Path
from unittest import skipUnless
from urllib.parse import quote

from django.contrib.auth import get_user_model
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.core.cache import cache
from django.test import override_settings
from rest_framework.authtoken.models import Token

from core.testing import image_upload
from news.models import Article
from payments.models import Payment, PaymentConfiguration
from programs.models import Program, FormField
from registrations.models import Registration, Attachment
from .playwright_config import launch_browser


@skipUnless(os.environ.get('RUN_BROWSER_TESTS')=='1','Set RUN_BROWSER_TESTS=1 to run browser tests.')
class ManagementBrowserTests(StaticLiveServerTestCase):
    def pick_date(self, selector, year, month, day, time=None):
        self.page.locator(selector).click()
        picker = self.page.locator('dialog.persian-picker')
        picker.get_by_label('سال', exact=True).select_option(str(year))
        picker.get_by_label('ماه', exact=True).select_option(str(month))
        picker.locator(f'[data-date="{year}/{month:02}/{day:02}"]').click()
        if time:
            picker.get_by_label('ساعت', exact=True).select_option(time[0])
            picker.get_by_label('دقیقه', exact=True).select_option(time[1])
        picker.locator('[data-apply]').click()

    def test_persian_date_inputs_and_conversion(self):
        from playwright.sync_api import expect
        self.login()
        self.visit('/admin/programs/new/')
        program_date = self.page.locator('#program-date')
        expect(program_date).to_have_attribute('type', 'text')
        expect(program_date).to_have_attribute('readonly', '')
        self.pick_date('#program-date', 1405, 1, 1, ('12', '30'))
        expect(program_date).to_have_value('1405/01/01 12:30')
        program_date.press_sequentially('1234')
        expect(program_date).to_have_value('1405/01/01 12:30')
        for width in (375, 1366):
            self.page.set_viewport_size({'width': width, 'height': 812})
            program_date.press('Enter')
            picker = self.page.locator('dialog.persian-picker')
            expect(picker).to_be_visible()
            picker.get_by_label('سال', exact=True).select_option('1402')
            picker.get_by_label('ماه', exact=True).select_option('12')
            expect(picker.locator('[data-date="1402/12/30"]')).to_have_count(0)
            self.assertTrue(self.page.evaluate('document.documentElement.scrollWidth <= innerWidth'))
            self.page.keyboard.press('Escape')
        expect(program_date).to_have_value('1405/01/01 12:30')
        converted = self.page.evaluate("""async () => {
          const d=await import('/static/frontend/persian-date.js');
          return [d.fromPersianDate('۱۴۰۵/۰۱/۰۱'),d.toPersianDate('2026-03-21'),
                  d.fromPersianDate('۱۴۰۲/۱۲/۳۰'),d.fromPersianDate('۱۴۰۳/۱۲/۳۰'),
                  d.parseDateTime('۱۴۰۵/۰۱/۰۱ ۱۲:۳۰'),d.displayDateTime('2026-03-21T09:00:00Z')];
        }""")
        self.assertEqual(converted, ['2026-03-21','1405/01/01',None,'2025-03-20','2026-03-21T09:00:00.000Z','1405/01/01 12:30'])
        self.visit('/admin/registrations/')
        expect(self.page.locator('#participants-from')).to_have_attribute('type','text')
        self.pick_date('#participants-from', 1405, 1, 1)
        self.page.locator('#management-filter button[type=submit]').click()
        expect(self.page).to_have_url(re.compile(r'date_from=2026-03-21'))
        self.page.reload()
        expect(self.page.locator('#participants-from')).to_have_value('1405/01/01')
        self.assertFalse(self.errors, self.errors)

    def test_appearance_tabs_and_unsaved_changes(self):
        from concurrent.futures import ThreadPoolExecutor
        from django.contrib.auth.models import Permission
        from playwright.sync_api import expect
        def grant():
            manager = get_user_model().objects.get(username='manager')
            manager.user_permissions.add(Permission.objects.get(content_type__app_label='sitecontent', codename='change_templatesettings'))
        with ThreadPoolExecutor(max_workers=1) as pool:
            pool.submit(grant).result()
        self.login()
        self.page.locator('.management-navigation a[href="/admin/appearance/"]').click()
        expect(self.page.locator('.appearance-tabs a')).to_have_count(3)
        expect(self.page.locator('.appearance-tabs a[aria-current=page]')).to_have_text('هدر')
        self.page.locator('#header-title').fill('تغییر ذخیره‌نشده')
        self.page.once('dialog', lambda dialog: dialog.dismiss())
        self.page.locator('.appearance-tabs a[href="/admin/appearance/footer/"]').click()
        expect(self.page.locator('#header-title')).to_have_value('تغییر ذخیره‌نشده')
        self.page.once('dialog', lambda dialog: dialog.accept())
        self.page.locator('.appearance-tabs a[href="/admin/appearance/footer/"]').click()
        expect(self.page.locator('#footer-editor')).to_be_visible()
        expect(self.page.locator('.appearance-tabs a[aria-current=page]')).to_have_text('فوتر')
        self.page.locator('.appearance-tabs a[href="/admin/appearance/homepage/"]').click()
        expect(self.page.locator('#homepage-visibility')).to_be_visible()
        self.page.reload()
        expect(self.page.locator('.appearance-tabs a[aria-current=page]')).to_have_text('صفحه اصلی')
        self.page.set_viewport_size({'width':375,'height':812})
        self.assertFalse(self.page.evaluate('document.documentElement.scrollWidth > innerWidth'))

    def test_homepage_hero_buttons_management(self):
        from concurrent.futures import ThreadPoolExecutor
        from django.contrib.auth.models import Permission
        from playwright.sync_api import expect
        def grant():
            manager = get_user_model().objects.get(username='manager')
            manager.user_permissions.add(Permission.objects.get(content_type__app_label='sitecontent', codename='change_templatesettings'))
        with ThreadPoolExecutor(max_workers=1) as pool:
            pool.submit(grant).result()
        self.login()
        self.visit('/admin/appearance/homepage/')
        self.page.locator('#hero-primary-title').fill('خبرهای کانون')
        self.page.locator('#hero-primary-url').fill('/news/')
        self.page.locator('#hero-secondary-title').fill('گالری کانون')
        self.page.locator('#hero-secondary-url').fill('/gallery/')
        buttons = '[{"id":"news","title":"خبرهای کانون","url":"/news/","style":"gold","target":"_self","enabled":true},{"id":"gallery","title":"گالری کانون","url":"/gallery/","style":"outline","target":"_self","enabled":true}]'
        first_slide = self.page.locator('.hero-slide-item').first
        first_slide.locator('.hero-slide-toggle').click()
        rows = first_slide.locator('.hero-button-row')
        rows.nth(0).locator('[data-button-key="title"]').fill('خبرهای کانون')
        rows.nth(0).locator('[data-button-key="url"]').fill('/news/')
        rows.nth(0).locator('[data-button-key="style"]').select_option('gold')
        rows.nth(0).locator('[data-button-key="target"]').select_option('_self')
        first_slide.locator('[data-button-add]').click()
        rows = first_slide.locator('.hero-button-row')
        rows.nth(2).locator('[data-button-key="title"]').fill('گالری کانون')
        rows.nth(2).locator('[data-button-key="url"]').fill('/gallery/')
        rows.nth(2).locator('[data-button-key="style"]').select_option('outline')
        rows.nth(2).locator('[data-button-key="target"]').select_option('_self')
        self.page.locator('#homepage-visibility button[type=submit]').click()
        expect(self.page.locator('#toast')).to_contain_text('ذخیره شد')
        self.page.reload()
        expect(self.page.locator('.hero-slide-item').first.locator('[data-slide-key="buttons_json"]')).to_have_value(re.compile('خبرهای کانون'))
        self.page.goto(self.live_server_url+'/')
        expect(self.page.locator('.mosque-hero-actions a').first).to_contain_text('خبرهای کانون')
        expect(self.page.locator('.mosque-hero-actions a').first).to_have_attribute('href', re.compile('/news/$'))
        expect(self.page.locator('.mosque-hero-actions a').last).to_contain_text('گالری کانون')
        self.page.set_viewport_size({'width':375,'height':812})
        self.assertFalse(self.page.evaluate('document.documentElement.scrollWidth > innerWidth'))

    def test_homepage_hero_image_management(self):
        from concurrent.futures import ThreadPoolExecutor
        from django.contrib.auth.models import Permission
        from playwright.sync_api import expect
        def grant():
            manager = get_user_model().objects.get(username='manager')
            manager.user_permissions.add(Permission.objects.get(content_type__app_label='sitecontent', codename='change_templatesettings'))
        with ThreadPoolExecutor(max_workers=1) as pool:
            pool.submit(grant).result()
        self.login()
        self.visit('/admin/appearance/homepage/')
        self.page.locator('#hero-image-file').set_input_files({'name':'hero.png','mimeType':'image/png','buffer':image_upload().read()})
        self.page.locator('#homepage-visibility button[type=submit]').click()
        expect(self.page.locator('#toast')).to_contain_text('ذخیره شد')
        self.page.reload()
        expect(self.page.locator('#hero-image-preview')).to_have_attribute('src', re.compile(r'/media/appearance/hero/'))
        self.page.goto(self.live_server_url+'/')
        expect(self.page.locator('.hero-slide.is-active img')).to_have_attribute('src', re.compile(r'/media/appearance/hero/'))
        expect(self.page.locator('.hero-slide.is-active img')).to_have_css('object-fit', 'contain')
        self.page.set_viewport_size({'width':375,'height':812})
        expect(self.page.locator('.hero-slide.is-active img')).to_have_attribute('src', re.compile(r'/media/appearance/hero/'))
        expect(self.page.locator('.hero-slide.is-active img')).to_have_css('object-fit', 'contain')
        self.assertFalse(self.page.evaluate('document.documentElement.scrollWidth > innerWidth'))

    def test_footer_editor_updates_public_footer(self):
        from concurrent.futures import ThreadPoolExecutor
        from django.contrib.auth.models import Permission
        from playwright.sync_api import expect

        def grant():
            manager = get_user_model().objects.get(username='manager')
            manager.user_permissions.add(Permission.objects.get(content_type__app_label='sitecontent', codename='change_templatesettings'))
        with ThreadPoolExecutor(max_workers=1) as pool:
            pool.submit(grant).result()
        self.login()
        self.page.locator('.management-navigation a[href="/admin/appearance/"]').click()
        self.page.locator('.appearance-tabs a[href="/admin/appearance/footer/"]').click()
        self.page.locator('#footer-address').fill('نشانی تازه فوتر')
        self.page.locator('#footer-add-column').click()
        self.page.locator('#column-title-2').fill('ستون تازه')
        self.page.locator('[data-action=link-add][data-column="2"]').click()
        self.page.locator('#link-2-0-title').fill('خبرهای تازه')
        self.page.locator('#link-2-0-url').fill('/news/')
        self.page.locator('#footer-editor button[type=submit]').click()
        expect(self.page.locator('#toast')).to_contain_text('ذخیره شد')
        self.page.reload()
        expect(self.page.locator('#footer-address')).to_have_value('نشانی تازه فوتر')
        self.page.set_viewport_size({'width':375,'height':812})
        self.page.goto(self.live_server_url+'/')
        expect(self.page.locator('.site-footer')).to_contain_text('ستون تازه')
        expect(self.page.locator('.site-footer')).to_contain_text('نشانی تازه فوتر')
        self.assertFalse(self.page.evaluate('document.documentElement.scrollWidth > innerWidth'))

    def test_header_editor_to_public_site(self):
        from concurrent.futures import ThreadPoolExecutor
        from django.contrib.auth.models import Permission
        from playwright.sync_api import expect

        def grant():
            manager = get_user_model().objects.get(username='manager')
            manager.user_permissions.add(Permission.objects.get(content_type__app_label='sitecontent', codename='change_templatesettings'))
        with ThreadPoolExecutor(max_workers=1) as pool:
            pool.submit(grant).result()
        self.login()
        self.visit('/admin/appearance/header/')
        self.page.locator('#header-title').fill('کانون تازه')
        self.page.once('dialog', lambda dialog: dialog.dismiss())
        self.page.locator('.management-navigation a[href="/admin/"]').click()
        expect(self.page.locator('#header-title')).to_have_value('کانون تازه')
        self.page.locator('#header-add').click()
        row = self.page.locator('.header-menu-item').last
        row.locator('[data-field=title]').fill('پیوند آزمایشی')
        row.locator('[data-field=url]').fill('/news/')
        row.locator('[data-move=up]').click()
        self.page.locator('#header-button-enabled').check()
        self.page.locator('#header-button-title').fill('برنامه‌های ما')
        self.page.locator('#header-button-url').fill('/programs/')
        self.page.locator('#header-editor button[type=submit]').click()
        expect(self.page.locator('#toast')).to_contain_text('ذخیره شد')
        self.page.reload()
        expect(self.page.locator('#header-title')).to_have_value('کانون تازه')
        self.page.set_viewport_size({'width':375,'height':812})
        self.page.goto(self.live_server_url+'/')
        expect(self.page.locator('[data-template-region=header-brand]')).to_contain_text('کانون تازه')
        self.page.locator('#menu-toggle').click()
        expect(self.page.locator('#main-nav')).to_contain_text('پیوند آزمایشی')
        expect(self.page.locator('#main-nav')).to_contain_text('برنامه‌های ما')
        expect(self.page.locator('#auth-nav a[href="/account/"]')).to_be_visible()

    def setUp(self):
        super().setUp()
        from playwright.sync_api import expect
        expect.set_options(timeout=10000)
        cache.clear()
        self.media=tempfile.mkdtemp(prefix='marefat-management-public-')
        self.private=tempfile.mkdtemp(prefix='marefat-management-private-')
        self.override=override_settings(MEDIA_ROOT=self.media,PRIVATE_MEDIA_ROOT=self.private)
        self.override.enable()
        self.addCleanup(shutil.rmtree,self.media)
        self.addCleanup(shutil.rmtree,self.private)
        self.addCleanup(self.override.disable)
        manager=get_user_model().objects.create_user(username='manager',first_name='مدیر',password='Manager-Strong-4729!',is_staff=True)
        member=get_user_model().objects.create_user(username='member',password='Member-Strong-4729!')
        self.member_token=Token.objects.create(user=member).key
        self.program=Program.objects.create(title='اردوی فرهنگی کانون',description='برنامهٔ آزمایشی کانون',kind='camp',status='published',registration_open=True,login_required=False,price=150000)
        if self._testMethodName=='test_system_mobile_profile_prefill_is_editable':
            member.phone_number='09120000000'; member.save()
            self.program.requires_initial_approval=False
            self.program.save(update_fields=['requires_initial_approval'])
            FormField.objects.create(program=self.program,key='contact',label='موبایل پیگیری',kind='phone',system_role='registrant_mobile')
        Program.objects.create(title='کلاس معارف',description='برنامهٔ آزمایشی',status='draft')
        Article.objects.create(title='اطلاعیهٔ برنامه‌های کانون',body='<p>خبر آزمایشی برای بررسی پنل مدیریت.</p>',status='published')
        Article.objects.create(title='گزارش فعالیت‌های فرهنگی',body='<p>پیش‌نویس آزمایشی</p>')
        registration=Registration.objects.create(program=self.program,full_name='همراه آزمایشی کانون',phone='09123456789',amount=150000,status='awaiting_payment',form_snapshot=[{'key':'document','label':'مدرک ثبت‌نام','kind':'file'}],answers={'document':'consent.png'})
        Attachment.objects.create(registration=registration,field_key='document',file=image_upload(),original_name='consent.png')
        self.registration_id=str(registration.pk)
        self.payment=Payment.objects.create(registration=registration,amount=150000,receipt=image_upload('receipt.png'),reference='123456789')
        PaymentConfiguration.objects.create(card_enabled=True,card_number='6037991234567890',card_holder='کانون معرفت',bank_name='بانک نمونه')
        from playwright.sync_api import sync_playwright
        self.playwright=sync_playwright().start()
        self.browser=launch_browser(self.playwright.chromium)
        self.context=self.browser.new_context(viewport={'width':1440,'height':1060})
        self.page=self.context.new_page()
        self.errors=[]
        self.server_errors=[]
        self.page.on('pageerror',lambda error:self.errors.append(str(error)))
        self.page.on('response',lambda response:self.server_errors.append(f'{response.status} {response.url}') if response.status>=500 else None)
        Path('test-artifacts').mkdir(exist_ok=True)

    def tearDown(self):
        if hasattr(self,'context'):self.context.close()
        if hasattr(self,'browser'):self.browser.close()
        if hasattr(self,'playwright'):self.playwright.stop()
        super().tearDown()
        self.assertFalse(getattr(self,'server_errors',[]),'Unexpected server errors: '+str(getattr(self,'server_errors',[])))

    def visit(self,path):
        self.page.goto(self.live_server_url+path)
        self.page.wait_for_function("document.querySelector('#management-login-form') || document.querySelector('#management-main')?.dataset.ready === 'true'")

    def login(self):
        from playwright.sync_api import expect
        self.visit('/admin/')
        self.page.get_by_label('نام کاربری',exact=True).fill('manager')
        self.page.get_by_label('رمز عبور',exact=True).fill('Manager-Strong-4729!')
        self.page.get_by_role('button',name='ورود به مدیریت',exact=False).click()
        expect(self.page.get_by_role('heading',name='پیشخوان مدیریت',exact=True)).to_be_visible()

    def request(self,path,method='get',data=None):
        csrf=next((cookie['value'] for cookie in self.context.cookies() if cookie['name']=='csrftoken'),'')
        return getattr(self.context.request,method)(self.live_server_url+'/api/v1/'+path,headers={'X-CSRFToken':csrf},**({'data':data} if data is not None else {}))

    def screenshot(self,name):
        self.page.evaluate("document.activeElement?.blur();window.scrollTo({top:0,behavior:'instant'})")
        self.page.evaluate("() => new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))")
        self.page.screenshot(path='test-artifacts/'+name,full_page=True,animations='disabled')

    def test_public_tracking_minimal_entry_and_all_status_cards(self):
        from playwright.sync_api import expect
        from unittest.mock import patch
        cases=[
            ('approved','confirmed','approved',[],'ثبت‌نام شما تأیید شد!',['details']),
            ('awaiting_receipt','awaiting_payment','',[],'تأیید اولیه؛ در انتظار پرداخت',['receipt']),
            ('awaiting_review','awaiting_payment','awaiting_review',[],'درخواست شما در حال بررسی است',[]),
            ('needs_correction','awaiting_payment','needs_correction',['receipt'],'ثبت‌نام شما نیازمند اصلاح است',['receipt']),
            ('needs_correction','awaiting_payment','needs_correction',['answers'],'ثبت‌نام شما نیازمند اصلاح است',['answers']),
            ('needs_correction','awaiting_payment','needs_correction',['group'],'ثبت‌نام شما نیازمند اصلاح است',['group']),
            ('rejected','cancelled','rejected',[],'درخواست ثبت‌نام شما رد شد',['details']),
            ('cancelled','cancelled','',[],'ثبت‌نام شما لغو شده است',['details']),
        ]
        def create_rows():
            rows=[]
            for state,status,review,scopes,title,actions in cases:
                action='correct' if scopes else 'reject' if state=='rejected' else 'cancel'
                row=Registration.objects.create(program=self.program,phone='09123456789',full_name='PRIVATE-NAME',
                    amount=100,status=status,review_state=review,correction_scopes=scopes,answers={'private':'PRIVATE-ANSWER'},
                    public_message='PRIVATE-DETAIL',review_history=[{'action':action,'reason':'ineligible','internal_note':'PRIVATE-INTERNAL'}])
                rows.append(row)
            from django.db import connections
            connections.close_all()
            return rows
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=1) as pool:
            rows=pool.submit(create_rows).result()
        otp_requests=[]
        self.page.on('request',lambda request:otp_requests.append(request.url) if '/otp-request/' in request.url else None)
        with patch('registrations.otp.get_provider') as provider:
            for width in [1366,375]:
                self.page.set_viewport_size({'width':width,'height':900})
                self.page.goto(self.live_server_url+'/track/')
                expect(self.page.locator('#public-status-form')).to_be_visible()
                expect(self.page.get_by_role('heading',name='پیگیری ثبت‌نام',exact=True)).to_have_count(1)
                expect(self.page.locator('.tracking-guide')).to_have_count(0)
                self.assertEqual(self.page.locator('input:visible').count(),1)
                expect(self.page.locator('#tracking-result')).not_to_be_visible()
                self.screenshot(f'tracking-entry-{width}.png')
                for index,((state,_,__,scopes,title,actions),row) in enumerate(zip(cases,rows)):
                    self.page.locator('#tracking-code').fill(row.tracking_code)
                    self.page.get_by_role('button',name='مشاهده وضعیت ثبت‌نام',exact=True).click()
                    result=self.page.locator('#tracking-result')
                    expect(result.get_by_role('heading',name=title,exact=True)).to_be_visible()
                    expect(self.page.locator('#public-status-form')).not_to_be_visible()
                    expect(result).to_contain_text(self.program.title)
                    expect(result).not_to_contain_text('PRIVATE')
                    expect(result).not_to_contain_text('09123456789')
                    actual=result.locator('[data-tracking-action]').evaluate_all('nodes=>nodes.map(node=>node.dataset.trackingAction)')
                    self.assertEqual(actual,actions)
                    if state in ['needs_correction','rejected','cancelled']:
                        expect(result).to_contain_text('عدم احراز شرایط برنامه')
                    if state=='awaiting_receipt':
                        expect(result.get_by_role('button',name='پرداخت و ارسال رسید',exact=True)).to_be_visible()
                    if actions:
                        result.locator('[data-tracking-action]').first.click()
                        expect(self.page.locator('#tracking-mobile')).to_be_visible()
                        expect(self.page.locator('#ownership-code')).to_have_text(row.tracking_code)
                        expect(self.page.locator('#otp-code')).not_to_be_visible()
                        self.page.locator('#otp-back').click()
                        expect(result).to_be_visible()
                    self.assertFalse(self.page.evaluate('document.documentElement.scrollWidth>innerWidth'))
                    if index in [0,1,2,3,6]: self.screenshot(f'tracking-{state}-{width}.png')
                    result.get_by_role('button',name='پیگیری ثبت‌نام دیگر',exact=True).click()
                    expect(self.page.locator('#tracking-code')).to_be_focused()
                    expect(self.page.locator('#tracking-code')).to_have_value('')
                # Readable error with the original code preserved for correction.
                self.page.locator('#tracking-code').fill('0000000000')
                self.page.get_by_role('button',name='مشاهده وضعیت ثبت‌نام',exact=True).click()
                expect(self.page.locator('#public-status-form [data-error]')).to_be_visible()
                expect(self.page.locator('#tracking-result')).not_to_be_visible()
                expect(self.page.locator('#tracking-code')).to_have_value('0000000000')
                held=[]
                self.page.route('**/api/v1/registrations/public-status/',lambda route:held.append(route))
                self.page.locator('#tracking-code').fill(rows[0].tracking_code)
                with self.page.expect_request('**/api/v1/registrations/public-status/'):
                    self.page.locator('#public-status-form [type=submit]').click()
                expect(self.page.locator('#public-status-form')).to_have_attribute('aria-busy','true')
                expect(self.page.locator('#public-status-form [type=submit]')).to_be_disabled()
                self.assertEqual(len(held),1)
                held[0].continue_()
                expect(self.page.locator('#tracking-result h1')).to_have_text('ثبت‌نام شما تأیید شد!')
                self.page.unroute('**/api/v1/registrations/public-status/')
            provider.assert_not_called()
        self.assertFalse(otp_requests)
        self.assertFalse(self.errors,self.errors)

    @override_settings(DEBUG=True,DJANGO_ENV='development',OTP_PROVIDER='console',OTP_DEVELOPMENT_EXPLICIT=True)
    def test_family_shared_browser_mobile_national_id_payment_and_otp(self):
        from playwright.sync_api import expect
        from unittest.mock import patch
        from registrations.tests.test_participants import national
        self.login();self.visit('/admin/programs/new/')
        self.page.locator('#program-title').fill('ثبت‌نام خانواده‌ها')
        self.page.locator('#program-description').fill('برنامه آزمایشی شرکت‌کنندگان مستقل')
        self.page.locator('#program-price').fill('100');self.page.locator('#program-login').uncheck()
        self.page.get_by_role('button',name='ذخیره و تنظیم فرم',exact=True).click()
        expect(self.page.locator('#add-field')).to_be_visible()
        program_id=self.page.url.split('/programs/')[1].split('/')[0]
        for index,(kind,label,role) in enumerate([('text','کد ملی شرکت‌کننده','national_id'),('phone','موبایل والد','registrant_mobile'),('text','نام شرکت‌کننده','')]):
            self.page.locator('#new-field-kind').select_option(kind);self.page.locator('#add-field').click()
            self.page.locator(f'#builder-label-{index}').fill(label)
            if role:self.page.locator(f'#system-role-{index}').select_option(role)
        with self.page.expect_response(lambda response:'/form-fields/' in response.url and response.request.method=='PUT') as saved:
            self.page.get_by_role('button',name='ذخیرهٔ فرم ثبت‌نام',exact=True).click()
        self.assertEqual(saved.value.status,200,saved.value.text())
        fields=saved.value.json();identity=fields[0]['key'];mobile=fields[1]['key'];name=fields[2]['key']
        self.visit(f'/admin/programs/{program_id}/edit/')
        self.page.locator('#prevent-duplicate-national-id').check()
        self.page.locator('#program-status').select_option('published');self.page.locator('#program-open').check()
        self.page.get_by_role('button',name='ذخیرهٔ برنامه',exact=True).click()
        expect(self.page.get_by_role('heading',name='کلاس‌ها و اردوها',exact=True)).to_be_visible()
        guest=self.browser.new_context(viewport={'width':375,'height':900})
        try:
            page=guest.new_page();errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
            page.goto(self.live_server_url+f'/programs/{program_id}/register/')
            codes=[];posts=[]
            page.on('request',lambda request:posts.append(request.url) if request.method=='POST' and request.url.endswith('/registrations/') else None)
            for index in range(2):
                form=page.locator('#registration-form');expect(form).to_be_visible()
                for key in [identity,mobile,name]:expect(form.locator('#answer-'+key)).to_have_value('')
                form.locator('#answer-'+identity).fill('1111111111')
                form.locator('#answer-'+mobile).fill('09123456789');form.locator('#answer-'+name).fill('شرکت‌کننده '+str(index+1))
                form.locator('[type=submit]').click()
                expect(form.locator('#answer-'+identity)).to_have_attribute('aria-invalid','true')
                value=national(12345678+index).translate(str.maketrans('0123456789','۰۱۲۳۴۵۶۷۸۹'))
                form.locator('#answer-'+identity).fill(value)
                form.locator('[type=submit]').evaluate('button=>{button.click();button.click()}')
                expect(page.locator('#tracking-result h1')).to_have_text('تأیید اولیه؛ در انتظار پرداخت')
                expect(page.locator('.creation-payment')).to_be_visible()
                expect(page.get_by_role('button',name='کپی شماره کارت',exact=True)).to_be_visible()
                codes.append(page.locator('.tracking-code').inner_text())
                self.assertEqual(len(posts),index+1)
                self.assertFalse(page.evaluate('document.documentElement.scrollWidth>innerWidth'))
                page.evaluate("document.activeElement?.blur();scrollTo({top:0,behavior:'instant'})")
                page.screenshot(path=f'test-artifacts/family-result-{index}-375.png',full_page=True)
                if index==0:page.get_by_role('link',name='ثبت‌نام فرد دیگر در همین برنامه',exact=True).click()
            self.assertNotEqual(codes[0],codes[1])
            page.set_viewport_size({'width':1366,'height':900})
            page.screenshot(path='test-artifacts/family-result-1366.png',full_page=True)
            page.locator('[data-tracking-action="receipt"]').click()
            expect(page.get_by_role('heading',name='تأیید موبایل برای ارسال رسید',exact=True)).to_be_visible()
            page.screenshot(path='test-artifacts/family-mobile-entry-1366.png',full_page=True)
            with patch('registrations.otp_providers.print') as console:
                page.get_by_role('button',name='دریافت کد تأیید',exact=True).click()
                expect(page.locator('#otp-code')).to_be_visible()
                code=re.search(r'code=([0-9]{6})',console.call_args.args[0]).group(1)
            expect(page.locator('#otp-destination')).not_to_contain_text('09123456789')
            expect(page.locator('#otp-edit-mobile')).to_be_visible()
            page.evaluate("document.activeElement?.blur();scrollTo({top:0,behavior:'instant'})")
            page.screenshot(path='test-artifacts/family-otp-1366.png',full_page=True)
            page.set_viewport_size({'width':375,'height':900})
            page.evaluate("document.activeElement?.blur();scrollTo({top:0,behavior:'instant'})")
            page.screenshot(path='test-artifacts/family-otp-375.png',full_page=True)
            persian=code.translate(str.maketrans('0123456789','۰۱۲۳۴۵۶۷۸۹'))
            page.locator('#otp-code').evaluate("(node,value)=>{const data=new DataTransfer();data.setData('text/plain',value);node.dispatchEvent(new ClipboardEvent('paste',{clipboardData:data,bubbles:true,cancelable:true}));}",persian)
            expect(page.locator('#otp-code')).to_have_value(code)
            page.get_by_role('button',name='تأیید و ادامه اقدام',exact=True).click()
            expect(page.locator('#receipt')).to_be_visible()
            page.evaluate("document.activeElement?.blur();scrollTo({top:0,behavior:'instant'})")
            page.screenshot(path='test-artifacts/family-payment-375.png',full_page=True)
            page.locator('#receipt').set_input_files({'name':'family.png','mimeType':'image/png','buffer':image_upload().read()})
            page.get_by_role('button',name='ارسال رسید پرداخت',exact=False).click()
            expect(page.get_by_role('heading',name='رسید پرداخت شما دریافت شد',exact=True)).to_be_visible()
            expect(page.locator('#receipt-form')).to_have_count(0)
            records=self.request('registrations/?program='+program_id).json()['results']
            self.assertEqual(len(records),2)
            self.assertEqual({row['phone'] for row in records},{'09123456789'})
            self.assertEqual({row['answers'][identity] for row in records},{national(),national(12345679)})
            self.assertEqual(sorted(len(row['notifications']) for row in records),[1,2])
            first=next(row for row in records if row['tracking_code']==codes[0])
            self.assertEqual(guest.request.get(self.live_server_url+f'/api/v1/registrations/{first["id"]}/').status,401)
            page.get_by_role('link',name='ثبت‌نام فرد دیگر در همین برنامه',exact=True).click()
            form=page.locator('#registration-form');expect(form.locator('#answer-'+name)).to_have_value('')
            form.locator('#answer-'+identity).fill(national());form.locator('#answer-'+mobile).fill('09123456789');form.locator('#answer-'+name).fill('درخواست تکراری')
            form.locator('[type=submit]').click()
            expect(form.locator('#answer-'+identity)).to_have_attribute('aria-invalid','true')
            expect(form).to_contain_text('ثبت‌نام فعالی وجود دارد')
            self.assertEqual(self.request('registrations/?program='+program_id).json()['count'],2)
            self.assertFalse(errors,errors)
        finally:guest.close()

    def test_program_participants_filters_pagination_dynamic_detail_and_mobile(self):
        from concurrent.futures import ThreadPoolExecutor
        from django.db import connections
        from datetime import datetime
        from zoneinfo import ZoneInfo
        from playwright.sync_api import expect
        def fixtures():
            try:
                snapshot=[{'key':'name','kind':'text','label':'نام شرکت‌کننده','profile_source':'full_name'},
                    {'key':'mobile','kind':'phone','label':'موبایل','system_role':'registrant_mobile'},
                    {'key':'nid','kind':'text','label':'کد ملی','system_role':'national_id'},
                    {'key':'info','kind':'static_text','label':'راهنمای فرم','content':'متن ثابت فرم'},
                    {'key':'food','kind':'select','label':'غذای اردو','choices':['گیاهی']}]
                program=Program.objects.create(title='مدیریت شرکت‌کنندگان',description='Fixture',capacity=40)
                for index in range(23):
                    row=Registration.objects.create(program=program,full_name='UNBOUND-NAME',phone='09999999999',
                        registration_group='women',status='awaiting_payment',review_state='awaiting_review',amount=100,
                        form_snapshot=snapshot,answers={'name':'همراه آزمایشی '+str(index),'mobile':'09123456789','nid':'0012345678','food':'گیاهی'})
                    Registration.objects.filter(pk=row.pk).update(created_at=datetime(2026,11,9,12,tzinfo=ZoneInfo('Asia/Tehran')))
                    Payment.objects.create(registration=row,amount=100,status='pending')
                return program.pk
            finally:connections.close_all()
        with ThreadPoolExecutor(max_workers=1) as pool: program_id=pool.submit(fixtures).result()
        self.login();self.visit('/admin/registrations/?program='+str(program_id))
        expect(self.page.get_by_role('heading',name='شرکت‌کنندگان مدیریت شرکت‌کنندگان',exact=True)).to_be_visible()
        expect(self.page.locator('tbody tr')).to_have_count(20)
        expect(self.page.locator('thead')).to_contain_text('کد ملی')
        expect(self.page.locator('tbody')).not_to_contain_text('UNBOUND-NAME')
        expect(self.page.locator('tbody')).not_to_contain_text('09999999999')
        self.page.locator('#management-filter [name=search]').fill('۰۹۱۲۳۴۵۶۷۸۹')
        self.page.locator('[name=registration_group]').select_option('women')
        self.page.locator('[name=review_state]').select_option('awaiting_review')
        self.page.locator('[name=payment_state]').select_option('pending')
        self.pick_date('#participants-from', 1405, 8, 18)
        self.pick_date('#participants-to', 1405, 8, 18)
        self.page.get_by_role('button',name='اعمال فیلتر',exact=True).click()
        expect(self.page.locator('.management-pagination')).to_contain_text('۲۳')
        self.page.get_by_role('link',name='صفحهٔ بعد',exact=True).click()
        expect(self.page.locator('tbody tr')).to_have_count(3)
        for value in ['page=2','registration_group=women','review_state=awaiting_review','payment_state=pending','date_from=2026-11-09']:
            self.assertIn(value,self.page.url)
        self.screenshot('participants-filtered-desktop.png')
        self.page.locator('tbody a.table-link').first.click()
        expect(self.page.get_by_role('heading',name='پاسخ‌های فرم اختصاصی',exact=True)).to_be_visible()
        expect(self.page.locator('.snapshot-content')).to_contain_text('متن ثابت فرم')
        expect(self.page.locator('.snapshot-content')).to_contain_text('غذای اردو')
        expect(self.page.locator('.snapshot-content')).to_contain_text('گیاهی')
        expect(self.page.locator('#registration-decision')).to_be_visible()
        self.page.get_by_role('link',name='بازگشت به ثبت‌نام‌ها',exact=True).click()
        expect(self.page.locator('tbody tr')).to_have_count(3)
        self.assertIn('page=2',self.page.url)
        self.page.set_viewport_size({'width':375,'height':900})
        self.assertFalse(self.page.evaluate('document.documentElement.scrollWidth>innerWidth'))
        self.screenshot('participants-filtered-mobile.png')
        self.assertFalse(self.errors,self.errors)

    def test_participant_live_mobile_search_debounce_races_history_and_no_reload(self):
        import json
        from urllib.parse import urlparse,parse_qs
        from concurrent.futures import ThreadPoolExecutor
        from django.db import connections
        from playwright.sync_api import expect
        def fixtures():
            try:
                program=Program.objects.create(title='جست‌وجوی لحظه‌ای',description='Fixture',capacity=50)
                snapshot=[{'key':'contact','kind':'phone','system_role':'registrant_mobile'},
                    {'key':'name','kind':'text','profile_source':'full_name'}]
                for index in range(24):
                    Registration.objects.create(program=program,phone='09999999999',amount=0,status='confirmed',registration_group='women',
                        form_snapshot=snapshot,answers={'contact':'09123456789' if index<23 else '09351112233','name':f'والد {index}' if index<23 else 'نتیجه جدید'})
                other=Program.objects.create(title='Other',description='Other')
                Registration.objects.create(program=other,phone='09351112233',amount=0,status='confirmed')
                return program.pk
            finally:connections.close_all()
        with ThreadPoolExecutor(max_workers=1) as pool: program_id=pool.submit(fixtures).result()
        self.login();self.visit(f'/admin/registrations/?program={program_id}&registration_group=women&page=2')
        expect(self.page.locator('tbody tr')).to_have_count(4)
        input=self.page.locator('#management-filter [name=search]')
        documents=[];requests=[]
        self.page.on('request',lambda request:documents.append(request.url) if request.resource_type=='document' else None)
        self.page.on('request',lambda request:requests.append(request.url) if '/api/v1/registrations/?' in request.url else None)
        self.page.evaluate("window.liveSearchSentinel='same-document'")
        input.fill('0');self.page.wait_for_timeout(70);input.fill('09');self.page.wait_for_timeout(70);input.fill('۰۹۱۲')
        expect(self.page.locator('[data-participant-live]')).to_contain_text('در حال جست‌وجو')
        expect(self.page.locator('tbody tr')).to_have_count(20)
        expect(self.page.locator('[data-participant-heading]')).to_contain_text('۲۳ نتیجه')
        self.assertEqual(len(requests),1)
        self.assertNotIn('page=',self.page.url)
        expect(input).to_be_focused();expect(input).to_have_value('۰۹۱۲')
        self.assertIn('registration_group=women',self.page.url)
        self.page.get_by_role('link',name='صفحهٔ بعد',exact=True).click()
        expect(self.page.locator('tbody tr')).to_have_count(3)
        input.fill('');expect(self.page.locator('[data-participant-heading]')).to_contain_text('۲۴ نتیجه')
        expect(self.page.locator('tbody tr')).to_have_count(20)
        self.assertNotIn('page=',self.page.url)
        input.fill('no-match-here')
        expect(self.page.locator('[data-participant-results]')).to_contain_text('هیچ ثبت‌نامی')
        # Ignore AbortSignal in this test only: the independent ticket check
        # must still reject an old response delivered after the newer result.
        self.page.evaluate("window.originalParticipantFetch=window.fetch;window.fetch=(url,options={})=>window.originalParticipantFetch(url,String(url).includes('/api/v1/registrations/?') ? {...options,signal:undefined} : options)")
        held=[]
        def hold_old(route):
            if parse_qs(urlparse(route.request.url).query).get('search')==['0912']:held.append(route)
            else:route.continue_()
        self.page.route('**/api/v1/registrations/**',hold_old)
        with self.page.expect_request(lambda request:parse_qs(urlparse(request.url).query).get('search')==['0912']):input.fill('0912')
        expect(self.page.locator('[data-participant-results]')).to_have_attribute('aria-busy','true')
        old=self.request(f'registrations/?program={program_id}&registration_group=women&search=0912').json()
        input.fill('0935')
        expect(self.page.locator('[data-participant-heading]')).to_contain_text('۱ نتیجه')
        expect(self.page.locator('tbody')).to_contain_text('نتیجه جدید')
        self.assertEqual(len(held),1)
        held[0].fulfill(status=200,content_type='application/json',body=json.dumps(old))
        self.page.wait_for_timeout(400)
        expect(self.page.locator('tbody tr')).to_have_count(1)
        expect(self.page.locator('tbody')).not_to_contain_text('والد')
        self.page.unroute('**/api/v1/registrations/**',hold_old)
        self.page.evaluate('window.fetch=window.originalParticipantFetch')
        # Persian IME must not trigger incomplete searches.
        before=len(requests)
        input.dispatch_event('compositionstart');input.fill('والد');self.page.wait_for_timeout(400)
        self.assertEqual(len(requests),before)
        input.dispatch_event('compositionend')
        expect(self.page.locator('[data-participant-heading]')).to_contain_text('۲۳ نتیجه')
        self.assertFalse(documents)
        self.assertEqual(self.page.evaluate('window.liveSearchSentinel'),'same-document')
        self.page.reload();expect(input).to_have_value('والد')
        expect(self.page.locator('[data-participant-heading]')).to_contain_text('۲۳ نتیجه')
        self.page.go_back()
        expect(self.page.locator('tbody tr')).to_have_count(3)
        expect(input).to_have_value('۰۹۱۲')
        self.assertIn('page=2',self.page.url)
        self.assertFalse(self.errors,self.errors)

    def verify_console_otp(self,page):
        from unittest.mock import patch
        from playwright.sync_api import expect
        expect(page.locator('#tracking-result')).to_be_visible()
        page.locator('[data-tracking-action]').first.click()
        with override_settings(DEBUG=True,DJANGO_ENV='development',OTP_PROVIDER='console',OTP_DEVELOPMENT_EXPLICIT=True),patch('registrations.otp_providers.print') as console:
            page.get_by_role('button',name='دریافت کد تأیید',exact=True).click()
            expect(page.locator('#otp-code')).to_be_visible()
            code=re.search(r'code=([0-9]{6})',console.call_args.args[0]).group(1)
            page.locator('#otp-code').fill(code)
            page.get_by_role('button',name='تأیید و ادامه اقدام',exact=True).click()
            expect(page.get_by_role('heading',name='مسیر همراهی تو',exact=True)).to_be_visible()

    def test_system_mobile_profile_prefill_is_editable(self):
        from playwright.sync_api import expect
        self.page.goto(self.live_server_url+'/login/')
        self.page.locator('#auth-username').fill('member'); self.page.locator('#auth-password').fill('Member-Strong-4729!')
        self.page.get_by_role('button',name='ورود به حساب',exact=False).click()
        expect(self.page.get_by_role('heading',name='ثبت‌نام‌های من')).to_be_visible()
        self.page.goto(self.live_server_url+f'/programs/{self.program.pk}/register/')
        expect(self.page.locator('#answer-contact')).to_have_value('09120000000')
        self.page.locator('#answer-contact').fill('09129999999')
        self.page.locator('#registration-form [type="submit"]').click()
        expect(self.page.locator('#tracking-result')).to_be_visible()
        self.page.locator('[data-tracking-action="receipt"]').click()
        expect(self.page.locator('#tracking-mobile')).to_have_value('09129999999')
        profile=self.context.request.get(self.live_server_url+'/api/v1/auth/me/',headers={'Authorization':'Token '+self.member_token}).json()
        self.assertEqual(profile['phone_number'],'09120000000')

    @override_settings(DEBUG=True,DJANGO_ENV='development',OTP_PROVIDER='console',OTP_DEVELOPMENT_EXPLICIT=True)
    def test_mobile_builder_signup_console_otp_tracking_receipt_and_correction(self):
        from playwright.sync_api import expect
        from unittest.mock import patch
        self.login(); self.visit('/admin/programs/new/')
        self.page.locator('#program-title').fill('پیگیری ثبت‌نام با تأیید موبایل')
        self.page.locator('#program-description').fill('ثبت‌نام چندمرحله‌ای با کد ده‌رقمی و OTP')
        self.page.locator('#program-price').fill('100'); self.page.locator('#program-login').uncheck()
        self.page.get_by_role('button',name='ذخیره و تنظیم فرم',exact=True).click()
        expect(self.page.get_by_role('heading',name='فرم اختصاصی ثبت‌نام',exact=True)).to_be_visible()
        program_id=self.page.url.split('/programs/')[1].split('/')[0]
        self.page.locator('#new-field-kind').select_option('phone'); self.page.locator('#add-field').click()
        self.page.locator('#builder-label-0').fill('شماره همراه پیگیری')
        self.page.locator('#system-role-0').select_option('registrant_mobile')
        self.page.locator('#new-field-kind').select_option('text'); self.page.locator('#add-field').click()
        self.page.locator('#builder-label-1').fill('یادداشت شرکت‌کننده')
        self.page.locator('#add-page').click()
        with self.page.expect_response(lambda response:'/form-fields/' in response.url and response.request.method=='PUT') as saved:
            self.page.get_by_role('button',name='ذخیرهٔ فرم ثبت‌نام',exact=True).click()
        self.assertEqual(saved.value.status,200,saved.value.text())
        mobile_key=next(field['key'] for field in saved.value.json() if field['system_role']=='registrant_mobile')
        note_key=next(field['key'] for field in saved.value.json() if field['kind']=='text')
        self.visit(f'/admin/programs/{program_id}/edit/')
        self.page.locator('#program-status').select_option('published'); self.page.locator('#program-open').check()
        self.page.get_by_role('button',name='ذخیرهٔ برنامه',exact=True).click()
        expect(self.page.get_by_role('heading',name='کلاس‌ها و اردوها',exact=True)).to_be_visible()
        guest=self.browser.new_context(viewport={'width':375,'height':812})
        try:
            page=guest.new_page(); page.goto(self.live_server_url+f'/programs/{program_id}/register/')
            form=page.locator('#registration-form')
            expect(form.locator('#full-name')).to_have_count(0)
            form.locator('#answer-'+mobile_key).fill('۰۹۱۲۳۴۵۶۷۸۹'); form.locator('#answer-'+note_key).fill('Original')
            form.get_by_role('button',name='مرحله بعد',exact=True).click()
            form.get_by_role('button',name='مرحله بعد',exact=True).click()
            with page.expect_response(lambda response:'/api/v1/registrations/' in response.url and response.request.method=='POST') as registration_response:
                form.get_by_role('button',name='ثبت‌نام نهایی',exact=False).click()
            self.assertEqual(registration_response.value.status, 201, registration_response.value.text())
            expect(page.locator('#tracking-result')).to_be_visible()
            tracking_code=page.locator('.tracking-code').inner_text()
            self.assertRegex(tracking_code,r'^[0-9]{10}$')
            expect(page.locator('#tracking-mobile')).not_to_be_visible()
            expect(page.locator('#tracking-result')).to_contain_text('تأیید اولیه؛ در انتظار پرداخت')
            self.assertEqual(page.locator('input:visible').count(),0)
            page.locator('[data-tracking-action="receipt"]').click()
            expect(page.locator('#tracking-mobile')).to_have_value('09123456789')
            page.locator('#tracking-mobile').fill('09129999999')
            with patch('registrations.otp_providers.print') as no_delivery:
                page.get_by_role('button',name='دریافت کد تأیید',exact=True).click()
                expect(page.locator('#otp-request-form')).to_contain_text('کد پیگیری و شماره موبایل')
                expect(page.locator('#otp-code')).not_to_be_visible()
                no_delivery.assert_not_called()
            page.locator('#tracking-mobile').fill('09123456789')
            page.screenshot(path='test-artifacts/tracking-mobile-entry.png',full_page=True,animations='disabled')
            with patch('registrations.otp_providers.DevelopmentConsoleProvider.send',side_effect=RuntimeError('test delivery failure')):
                page.get_by_role('button',name='دریافت کد تأیید',exact=True).click()
                expect(page.locator('#otp-request-form [data-error]')).to_contain_text('در دسترس نیست')
                expect(page.locator('#otp-code')).not_to_be_visible()
            with patch('registrations.otp_providers.print') as console:
                with page.expect_response(lambda response:'/otp-request/' in response.url) as requested:
                    page.get_by_role('button',name='دریافت کد تأیید',exact=True).click()
                expect(page.locator('#otp-code')).to_be_visible()
                otp=re.search(r'code=([0-9]{6})',console.call_args.args[0]).group(1)
            self.server_errors=[item for item in self.server_errors if '/otp-request/' not in item]
            self.assertNotIn(otp,requested.value.json().values())
            expect(page.locator('#otp-resend')).to_be_disabled()
            expect(page.locator('#otp-code')).to_have_value('')
            # A slow resend must remain disabled even when the old timer is zero.
            page.evaluate('window.originalNow=Date.now; Date.now=()=>window.originalNow()+61000')
            expect(page.locator('#otp-resend')).to_be_enabled()
            held=[]
            page.route('**/api/v1/registrations/otp-resend/',lambda route:held.append(route))
            page.locator('#otp-resend').click()
            page.wait_for_timeout(1200)
            expect(page.locator('#otp-resend')).to_be_disabled()
            self.assertEqual(len(held),1)
            page.locator('#otp-resend').dispatch_event('click')
            self.assertEqual(len(held),1)
            import json
            held[0].fulfill(status=429,content_type='application/json',headers={'Retry-After':'30'},
                body=json.dumps({'detail':'برای ارسال مجدد 30 ثانیه دیگر صبر کنید؛ فاصله ارسال‌ها حداقل ۶۰ ثانیه است.','code':'otp_resend_wait'}))
            expect(page.locator('#otp-verify-form [data-error]')).to_contain_text('حداقل ۶۰ ثانیه')
            expect(page.locator('#otp-verify-form [data-error]')).not_to_contain_text('تعداد درخواست‌ها زیاد است')
            expect(page.locator('#otp-resend')).to_be_disabled()
            page.evaluate('Date.now=window.originalNow')
            page.locator('#otp-back').click()
            page.locator('[data-tracking-action="receipt"]').click()
            expect(page.locator('#otp-code')).to_be_visible()
            expect(page.locator('#otp-resend')).to_be_disabled()
            page.evaluate("document.activeElement?.blur();window.scrollTo({top:0,behavior:'instant'})")
            page.screenshot(path='test-artifacts/otp-verification-mobile.png',full_page=True,animations='disabled')
            page.set_viewport_size({'width':1366,'height':900})
            self.assertFalse(page.evaluate('document.documentElement.scrollWidth>innerWidth'))
            page.screenshot(path='test-artifacts/otp-verification-desktop.png',full_page=True,animations='disabled')
            page.set_viewport_size({'width':375,'height':812})
            page.locator('#otp-code').fill(f'{(int(otp)+1)%1000000:06d}')
            page.get_by_role('button',name='تأیید و ادامه اقدام',exact=True).click()
            expect(page.locator('#otp-code')).to_have_attribute('aria-invalid','true')
            page.locator('#otp-code').fill(otp)
            page.get_by_role('button',name='تأیید و ادامه اقدام',exact=True).click()
            expect(page.get_by_role('heading',name='پرداخت و ارسال رسید',exact=True)).to_be_visible()
            expect(page.locator('#receipt')).to_be_focused()
            page.evaluate("document.activeElement?.blur();window.scrollTo({top:0,behavior:'instant'})")
            page.screenshot(path='test-artifacts/receipt-action-mobile.png',full_page=True,animations='disabled')
            registration_id=page.url.strip('/').split('/')[-1]
            self.assertTrue(next(cookie for cookie in guest.cookies() if cookie['name'].startswith('registration_otp_'))['httpOnly'])
            page.locator('#receipt').set_input_files({'name':'receipt.png','mimeType':'image/png','buffer':image_upload().read()})
            page.get_by_role('button',name='ارسال رسید پرداخت',exact=False).click()
            expect(page.get_by_role('heading',name='رسید پرداخت شما دریافت شد',exact=True)).to_be_visible()
            self.visit('/admin/registrations/?search='+tracking_code)
            expect(self.page.locator('tbody')).to_contain_text(tracking_code)
            self.visit(f'/admin/registrations/{registration_id}/')
            self.page.locator('#decision-reason').select_option('wrong_information')
            self.page.locator('#decision-public').fill('یادداشت را اصلاح کنید.')
            self.page.locator('[name="scopes"][value="answers"]').check()
            self.page.get_by_role('button',name='درخواست اصلاح',exact=True).click()
            expect(self.page.locator('#toast')).to_contain_text('تصمیم مدیر ثبت شد')
            page.reload(); expect(page.locator('#correction-form')).to_be_visible()
            correction=page.locator('#correction-form')
            expect(correction.locator('#answer-'+mobile_key)).to_have_value('09123456789')
            correction.locator('#answer-'+note_key).fill('Corrected')
            correction.get_by_role('button',name='مرحله بعد',exact=True).click()
            correction.get_by_role('button',name='مرحله بعد',exact=True).click()
            correction.get_by_role('button',name='ارسال اصلاحات برای بررسی مدیر',exact=True).click()
            expect(page.get_by_role('heading',name='در انتظار بررسی مسئول کانون',exact=True)).to_be_visible()
            expect(page.locator('.tracking-code')).to_have_text(tracking_code)
            self.assertFalse(page.evaluate('document.documentElement.scrollWidth>innerWidth'))
            page.screenshot(path='test-artifacts/otp-tracking-mobile.png',full_page=True,animations='disabled')
            self.assertEqual(self.request(f'registrations/{registration_id}/').json()['answers'][note_key],'Corrected')
        finally: guest.close()
        self.assertFalse(self.errors,self.errors)

    @override_settings(DEBUG=True,DJANGO_ENV='development',OTP_PROVIDER='console',OTP_DEVELOPMENT_EXPLICIT=True)
    def test_public_correction_status_then_otp_returns_to_requested_action(self):
        from playwright.sync_api import expect
        from unittest.mock import patch
        self.login();self.visit(f'/admin/registrations/{self.registration_id}/')
        self.page.locator('#decision-reason').select_option('invalid_receipt')
        self.page.locator('#decision-public').fill('PRIVATE-DETAIL: شماره حساب و اطلاعات شخصی')
        self.page.locator('#decision-internal').fill('PRIVATE-INTERNAL')
        self.page.locator('[name="scopes"][value="receipt"]').check()
        self.page.get_by_role('button',name='درخواست اصلاح',exact=True).click()
        expect(self.page.locator('#toast')).to_contain_text('تصمیم مدیر ثبت شد')
        code=self.request(f'registrations/{self.registration_id}/').json()['tracking_code']
        guest=self.browser.new_context(viewport={'width':375,'height':812})
        try:
            page=guest.new_page();page.goto(self.live_server_url+'/track/')
            expect(page.locator('#tracking-code')).to_be_visible()
            self.assertEqual(page.locator('input:visible').count(),1)
            page.locator('#tracking-code').fill(code)
            with patch('registrations.otp_providers.print') as output:
                page.get_by_role('button',name='مشاهده وضعیت ثبت‌نام',exact=True).click()
                expect(page.locator('#tracking-result')).to_contain_text('رسید پرداخت نامعتبر')
                output.assert_not_called()
            expect(page.locator('#main')).not_to_contain_text('PRIVATE')
            expect(page.locator('#main')).not_to_contain_text('09123456789')
            expect(page.get_by_role('button',name='اصلاح اطلاعات',exact=True)).to_have_count(0)
            page.locator('[data-tracking-action="receipt"]').click()
            expect(page.locator('#ownership-code')).to_have_text(code)
            page.locator('#tracking-mobile').fill('09123456789')
            with patch('registrations.otp_providers.print') as output:
                page.get_by_role('button',name='دریافت کد تأیید',exact=True).click()
                expect(page.locator('#otp-code')).to_be_visible()
                otp=re.search(r'code=([0-9]{6})',output.call_args.args[0]).group(1)
            page.locator('#otp-code').fill(otp)
            page.get_by_role('button',name='تأیید و ادامه اقدام',exact=True).click()
            expect(page.locator('#correction-receipt')).to_be_focused()
            expect(page.locator('#main')).to_contain_text('PRIVATE-DETAIL')
            expect(page.locator('#main')).not_to_contain_text('PRIVATE-INTERNAL')
            page.locator('#correction-receipt').set_input_files({'name':'corrected.png','mimeType':'image/png','buffer':image_upload().read()})
            page.get_by_role('button',name='ارسال اصلاحات برای بررسی مدیر',exact=True).click()
            expect(page.get_by_role('heading',name='در انتظار بررسی مسئول کانون',exact=True)).to_be_visible()
            self.visit(f'/admin/registrations/{self.registration_id}/')
            self.page.locator('#decision-reason').select_option('ineligible')
            self.page.locator('#decision-public').fill('PRIVATE-REJECTION')
            self.page.get_by_role('button',name='رد نهایی',exact=True).click()
            expect(self.page.locator('#toast')).to_contain_text('تصمیم مدیر ثبت شد')
            page.goto(self.live_server_url+'/track/');page.locator('#tracking-code').fill(code)
            page.get_by_role('button',name='مشاهده وضعیت ثبت‌نام',exact=True).click()
            expect(page.locator('#tracking-result')).to_contain_text('عدم احراز شرایط برنامه')
            expect(page.locator('#main')).not_to_contain_text('PRIVATE')
            self.assertFalse(page.evaluate('document.documentElement.scrollWidth>innerWidth'))
            page.screenshot(path='test-artifacts/public-tracking-status-mobile.png',full_page=True,animations='disabled')
        finally:guest.close()
        self.assertFalse(self.errors,self.errors)

    def test_optional_birth_date_for_unrestricted_group(self):
        from playwright.sync_api import expect
        self.login()
        response=self.request('programs/',method='post',data={'title':'شرط سنی گروهی','description':'Test','status':'draft',
            'registration_open':False,'login_required':False,'starts_at':'2030-06-15T10:00:00+03:30',
            'capacity_mode':'segmented','women_enabled':True,'men_enabled':True,'women_capacity':2,'men_capacity':2,'women_min_age':15})
        self.assertEqual(response.status,201,response.text()); pk=response.json()['id']
        self.assertEqual(self.request(f'programs/{pk}/form-fields/',method='put',data={'fields':[
            {'key':'dob','label':'تاریخ تولد','kind':'date','required':False,'system_role':'birth_date'},
            {'key':'contact','label':'Mobile','kind':'phone','system_role':'registrant_mobile'},
            {'key':'second','label':'مرحله دوم','kind':'page_break','required':False}]}).status,200)
        self.assertEqual(self.request(f'programs/{pk}/',method='patch',data={'status':'published','registration_open':True}).status,200)
        guest=self.browser.new_context()
        try:
            page=guest.new_page(); page.goto(self.live_server_url+f'/programs/{pk}/register/')
            form=page.locator('#registration-form'); form.locator('#registration-group').select_option('men')
            form.locator('#answer-contact').fill('09123456789')
            self.assertFalse(form.locator('#answer-dob').evaluate('node=>node.required'))
            form.get_by_role('button',name='مرحله بعد',exact=True).click()
            form.get_by_role('button',name='مرحله بعد',exact=True).click()
            with page.expect_response(lambda response:'/api/v1/registrations/' in response.url and response.request.method=='POST') as registration_response:
                form.get_by_role('button',name='ثبت‌نام نهایی',exact=False).click()
            self.assertEqual(registration_response.value.status, 201, registration_response.value.text())
            expect(page.locator('#tracking-result')).to_be_visible()
        finally: guest.close()

    def test_age_receipt_correction_decision_and_otp_access(self):
        from playwright.sync_api import expect
        self.login(); self.visit('/admin/programs/new/')
        self.page.locator('#program-title').fill('برنامه بررسی شرایط سنی')
        self.page.locator('#program-description').fill('آزمایش سن و اصلاح امن ثبت‌نام')
        self.pick_date('#program-date', 1409, 3, 25, ('10', '00'))
        self.page.locator('#program-price').fill('100')
        self.page.locator('#program-login').uncheck()
        self.page.locator('#capacity-mode').select_option('segmented')
        for key,minimum,maximum in [('women','15','16'),('men','17','18')]:
            self.page.locator('#'+key+'-enabled').check()
            self.page.locator('#'+key+'-capacity').fill('2')
            self.page.locator('#age-'+key+'_min_age').fill(minimum)
            self.page.locator('#age-'+key+'_max_age').fill(maximum)
        self.page.get_by_role('button',name='ذخیره و تنظیم فرم',exact=True).click()
        expect(self.page.get_by_role('heading',name='فرم اختصاصی ثبت‌نام',exact=True)).to_be_visible()
        program_id=self.page.url.split('/programs/')[1].split('/')[0]
        self.page.locator('#new-field-kind').select_option('date'); self.page.locator('#add-field').click()
        self.page.locator('#builder-label-0').fill('تاریخ تولد')
        self.page.locator('#system-role-0').select_option('birth_date')
        self.page.locator('#new-field-kind').select_option('text'); self.page.locator('#add-field').click()
        self.page.locator('#builder-label-1').fill('توضیح فردی')
        self.page.locator('#new-field-kind').select_option('phone'); self.page.locator('#add-field').click()
        self.page.locator('#builder-label-2').fill('موبایل پیگیری'); self.page.locator('#system-role-2').select_option('registrant_mobile')
        self.page.locator('#add-page').click()
        with self.page.expect_response(lambda response:'/form-fields/' in response.url and response.request.method=='PUT') as saved:
            self.page.get_by_role('button',name='ذخیرهٔ فرم ثبت‌نام',exact=True).click()
        self.assertEqual(saved.value.status,200,saved.value.text())
        fields=saved.value.json(); dob=next(field['key'] for field in fields if field['system_role']=='birth_date')
        note=next(field['key'] for field in fields if field['kind']=='text')
        mobile=next(field['key'] for field in fields if field['system_role']=='registrant_mobile')
        self.visit(f'/admin/programs/{program_id}/edit/')
        self.page.locator('#program-status').select_option('published'); self.page.locator('#program-open').check()
        self.page.get_by_role('button',name='ذخیرهٔ برنامه',exact=True).click()
        expect(self.page.get_by_role('heading',name='کلاس‌ها و اردوها',exact=True)).to_be_visible()
        guest=self.browser.new_context(viewport={'width':375,'height':812})
        try:
            page=guest.new_page(); page.goto(self.live_server_url+f'/programs/{program_id}/register/')
            form=page.locator('#registration-form')
            form.locator('#answer-'+mobile).fill('09123456789')
            form.locator('#registration-group').select_option('men')
            form.locator('#answer-'+dob).click()
            picker = page.locator('dialog.persian-picker')
            picker.get_by_label('سال', exact=True).select_option('1394')
            picker.get_by_label('ماه', exact=True).select_option('3')
            picker.locator('[data-date="1394/03/25"]').click()
            picker.locator('[data-apply]').click()
            form.locator('#answer-'+note).fill('Original')
            form.get_by_role('button',name='مرحله بعد',exact=True).click()
            expect(form.locator('#answer-'+dob)).to_have_attribute('aria-invalid','true')
            form.locator('#registration-group').select_option('women')
            expect(form.get_by_role('button',name='مرحله بعد',exact=True)).to_be_enabled()
            form.get_by_role('button',name='مرحله بعد',exact=True).click()
            form.get_by_role('button',name='مرحله بعد',exact=True).click()
            with page.expect_response(lambda response:'/api/v1/registrations/' in response.url and response.request.method=='POST') as final_response:
                form.get_by_role('button',name='ثبت‌نام نهایی',exact=False).click()
            self.assertEqual(final_response.value.status, 201, final_response.value.text())
            self.verify_console_otp(page)
            expect(page.get_by_role('heading',name='پرداخت و ارسال رسید',exact=True)).to_be_visible()
            registration_id=page.url.strip('/').split('/')[-1]
            private_page=page.url  # The scoped OTP cookie authorizes this private page.
            page.locator('#receipt').set_input_files({'name':'first.png','mimeType':'image/png','buffer':image_upload().read()})
            page.get_by_role('button',name='ارسال رسید پرداخت',exact=False).click()
            expect(page.get_by_role('heading',name='رسید پرداخت شما دریافت شد',exact=True)).to_be_visible()
            self.visit(f'/admin/registrations/{registration_id}/')
            self.page.locator('#decision-reason').select_option('wrong_information')
            self.page.locator('#decision-public').fill('لطفاً اطلاعات و رسید را اصلاح کنید.')
            self.page.locator('#decision-internal').fill('PRIVATE-QA')
            for scope in ['receipt','answers','group']: self.page.locator(f'[name="scopes"][value="{scope}"]').check()
            self.page.get_by_role('button',name='درخواست اصلاح',exact=True).click()
            expect(self.page.locator('#toast')).to_contain_text('تصمیم مدیر ثبت شد')
            page.goto(private_page)
            expect(page.locator('#correction-form')).to_be_visible()
            self.assertNotIn('#access=',page.url)
            expect(page.locator('#main')).not_to_contain_text('PRIVATE-QA')
            correction=page.locator('#correction-form')
            expect(correction.locator('#answer-'+note)).to_have_value('Original')
            correction.locator('#registration-group').select_option('men')
            expect(correction.locator('#answer-'+dob)).to_have_attribute('aria-invalid','true')
            correction.locator('#answer-'+dob).click()
            picker = page.locator('dialog.persian-picker')
            picker.get_by_label('سال', exact=True).select_option('1392')
            picker.get_by_label('ماه', exact=True).select_option('3')
            picker.locator('[data-date="1392/03/25"]').click()
            picker.locator('[data-apply]').click()
            correction.locator('#answer-'+note).fill('Corrected')
            correction.locator('#correction-receipt').set_input_files({'name':'corrected.png','mimeType':'image/png','buffer':image_upload().read()})
            correction.get_by_role('button',name='مرحله بعد',exact=True).click()
            correction.get_by_role('button',name='مرحله بعد',exact=True).click()
            with page.expect_response(lambda response:'/api/v1/registrations/' in response.url and '/correction/' in response.url and response.request.method=='POST') as correction_response:
                correction.get_by_role('button',name='ارسال اصلاحات برای بررسی مدیر',exact=True).click()
            self.assertEqual(correction_response.value.status, 200, correction_response.value.text())
            expect(page.get_by_role('heading',name='در انتظار بررسی مسئول کانون',exact=True)).to_be_visible()
            self.visit(f'/admin/registrations/{registration_id}/')
            self.page.get_by_role('button',name='تأیید ثبت‌نام',exact=True).click()
            expect(self.page.locator('#toast')).to_contain_text('تصمیم مدیر ثبت شد')
            page.reload(); expect(page.get_by_role('heading',name='ثبت‌نام شما با موفقیت تأیید شد')).to_be_visible()
            self.visit(f'/admin/registrations/{registration_id}/')
            self.page.locator('#decision-reason').select_option('ineligible'); self.page.locator('#decision-public').fill('شرایط شرکت احراز نشد.')
            self.page.get_by_role('button',name='رد نهایی',exact=True).click()
            expect(self.page.locator('#toast')).to_contain_text('تصمیم مدیر ثبت شد')
            page.reload(); expect(page.get_by_role('heading',name='درخواست ثبت‌نام شما رد شد',exact=True)).to_be_visible()
            expect(page.locator('#main')).to_contain_text('شرایط شرکت احراز نشد.')
            self.assertFalse(page.evaluate('document.documentElement.scrollWidth>innerWidth'))
            page.screenshot(path='test-artifacts/private-tracking-rejected-mobile.png',full_page=True,animations='disabled')
            result=self.request(f'registrations/{registration_id}/').json()
            self.assertEqual(result['registration_group'],'men'); self.assertEqual(result['answers'][note],'Corrected')
            self.assertEqual(len(result['payments']),2)
            expect(self.page.locator('#tracking-rotation')).to_have_count(0)
        finally: guest.close()
        self.assertFalse(self.errors,self.errors)

    def test_segmented_capacity_manager_to_guest_and_back(self):
        from playwright.sync_api import expect
        self.login()
        self.visit('/admin/programs/new/')
        self.page.locator('#program-title').fill('برنامه ظرفیت تفکیکی')
        self.page.locator('#program-description').fill('آزمایش کامل ظرفیت مستقل گروه‌ها')
        self.page.locator('#program-login').uncheck()
        self.page.locator('#capacity-mode').select_option('segmented')
        self.page.locator('#women-enabled').check(); self.page.locator('#women-capacity').fill('1')
        self.page.locator('#men-enabled').check(); self.page.locator('#men-capacity').fill('2')
        expect(self.page.locator('#program-capacity')).not_to_be_visible()
        self.page.get_by_role('button',name='ذخیره و تنظیم فرم',exact=True).click()
        expect(self.page.get_by_role('heading',name='فرم اختصاصی ثبت‌نام',exact=True)).to_be_visible()
        program_id=self.page.url.split('/programs/')[1].split('/')[0]
        self.page.locator('#new-field-kind').select_option('phone'); self.page.locator('#add-field').click()
        self.page.locator('#builder-label-0').fill('موبایل'); self.page.locator('#system-role-0').select_option('registrant_mobile')
        self.page.locator('#add-page').click()
        self.page.locator('.builder-page-tab').first.click()
        self.page.get_by_role('button',name='ذخیرهٔ فرم ثبت‌نام',exact=True).click()
        self.page.get_by_role('button',name='پیش‌نمایش فرم',exact=True).click()
        expect(self.page.locator('#preview-registration-group')).to_be_visible()
        mobile=next(field['key'] for field in self.request(f'programs/{program_id}/').json()['fields'] if field['system_role']=='registrant_mobile')
        self.visit(f'/admin/programs/{program_id}/edit/')
        self.page.locator('#program-status').select_option('published'); self.page.locator('#program-open').check()
        self.page.get_by_role('button',name='ذخیرهٔ برنامه',exact=True).click()
        expect(self.page.get_by_role('heading',name='کلاس‌ها و اردوها',exact=True)).to_be_visible()
        guest=self.browser.new_context(viewport={'width':375,'height':812})
        try:
            page=guest.new_page()
            page.goto(self.live_server_url+f'/programs/{program_id}/register/')
            form=page.locator('#registration-form')
            expect(form.locator('#full-name')).to_have_count(0)
            form.get_by_role('button',name='مرحله بعد',exact=True).click()
            expect(form.locator('#registration-group')).to_have_attribute('aria-invalid','true')
            form.locator('#answer-'+mobile).fill('09123456789')
            form.locator('#registration-group').select_option('women')
            form.get_by_role('button',name='مرحله بعد',exact=True).click()
            form.get_by_role('button',name='مرحله قبل',exact=True).click()
            expect(form.locator('#registration-group')).to_have_value('women')
            form.get_by_role('button',name='مرحله بعد',exact=True).click()
            form.get_by_role('button',name='مرحله بعد',exact=True).click()
            expect(form.locator('[data-review-content]')).to_contain_text('خانم‌ها')
            page.screenshot(path='test-artifacts/segmented-guest-review-mobile.png',full_page=True,animations='disabled')
            with page.expect_response(lambda response:'/api/v1/registrations/' in response.url and response.request.method=='POST') as registration_response:
                form.get_by_role('button',name='ثبت‌نام نهایی',exact=False).click()
            self.assertEqual(registration_response.value.status, 201, registration_response.value.text())
            expect(page.locator('#tracking-result')).to_be_visible()
            second=self.browser.new_context()
            try:
                other=second.new_page()
                other.goto(self.live_server_url+f'/programs/{program_id}/register/')
                expect(other.locator('#registration-group option[value="women"]')).to_be_disabled()
                expect(other.locator('#registration-group option[value="men"]')).not_to_be_disabled()
            finally:
                second.close()
        finally:
            guest.close()
        self.visit('/admin/registrations/?program='+program_id+'&registration_group=women')
        expect(self.page.locator('tbody')).to_contain_text('خانم‌ها')
        expect(self.page.locator('#management-main')).to_contain_text('۱ نتیجه')
        self.screenshot('segmented-management-registrations.png')
        self.assertFalse(self.errors,self.errors)

    def test_informational_program_has_no_public_registration_ui(self):
        from playwright.sync_api import expect
        self.login()
        self.visit('/admin/programs/new/')
        self.page.locator('#program-title').fill('برنامه اطلاع‌رسانی')
        self.page.locator('#program-description').fill('این برنامه نیازی به ثبت‌نام ندارد.')
        self.page.locator('#program-status').select_option('published')
        self.page.locator('#registration-enabled').select_option('false')
        expect(self.page.locator('#capacity-mode')).not_to_be_visible()
        self.page.get_by_role('button',name='ذخیرهٔ برنامه',exact=True).click()
        expect(self.page.get_by_role('heading',name='کلاس‌ها و اردوها',exact=True)).to_be_visible()
        result=self.request('programs/?search='+quote('برنامه اطلاع‌رسانی')).json()['results'][0]
        self.page.goto(self.live_server_url+f'/programs/{result["id"]}/')
        expect(self.page.locator('#main')).to_contain_text('اطلاع‌رسانی')
        expect(self.page.locator('#main a[href$="/register/"]')).to_have_count(0)
        expect(self.page.locator('#main')).not_to_contain_text('ثبت‌نام بسته')
        expect(self.page.locator('#main')).not_to_contain_text('ظرفیت باقی‌مانده')

    def test_dashboard_login_mobile_and_non_staff_access(self):
        from playwright.sync_api import expect
        self.visit('/admin/')
        self.screenshot('management-login.png')
        self.login()
        expect(self.page.locator('.stat-card')).to_have_count(4)
        expect(self.page.locator('.stat-card').nth(3).locator('strong')).to_have_text('۱')
        self.screenshot('management-dashboard.png')
        self.page.set_viewport_size({'width':390,'height':844})
        self.assertFalse(self.page.evaluate('document.documentElement.scrollWidth > innerWidth'))
        self.screenshot('management-mobile.png')
        self.page.get_by_role('button',name='باز کردن منوی مدیریت').click()
        expect(self.page.locator('#management-sidebar')).to_have_class('management-sidebar open')
        self.page.get_by_role('button',name='بستن منوی مدیریت').click(position={'x':10,'y':10})
        expect(self.page.locator('#management-sidebar')).not_to_have_class('management-sidebar open')
        self.page.get_by_role('button',name='باز کردن منوی مدیریت').click()
        self.page.locator('.management-navigation').get_by_role('link',name='خبرها و اطلاعیه‌ها',exact=True).click()
        expect(self.page.get_by_role('heading',name='خبرها و اطلاعیه‌ها',exact=True)).to_be_visible()
        self.assertFalse(self.page.evaluate('document.documentElement.scrollWidth > innerWidth'))
        self.page.get_by_role('button',name='باز کردن منوی مدیریت').click()
        self.page.get_by_role('button',name='خروج از مدیریت').click()
        expect(self.page.get_by_role('heading',name='ورود به پنل مدیریت')).to_be_visible()
        self.page.get_by_label('نام کاربری',exact=True).fill('member')
        self.page.get_by_label('رمز عبور',exact=True).fill('Member-Strong-4729!')
        self.page.get_by_role('button',name='ورود به مدیریت',exact=False).click()
        expect(self.page.locator('[data-error]')).to_contain_text('دسترسی مدیریت ندارد')
        self.assertFalse(self.errors,self.errors)

    def test_news_editor_publication_images_and_delete(self):
        from playwright.sync_api import expect
        self.login()
        self.visit('/admin/news/new/')
        self.page.locator('#news-title').fill('خبر جدید از پنل اختصاصی')
        self.page.wait_for_function("window.tinymce?.get('news-body')?.initialized")
        self.page.evaluate("body => tinymce.get('news-body').setContent(body)",'<p>متن خبر از ویرایشگر اختصاصی.</p>')
        self.page.locator('#news-status').select_option('published')
        image={'name':'cover.png','mimeType':'image/png','buffer':image_upload().read()}
        self.page.locator('#news-cover').set_input_files(image)
        self.page.locator('#gallery-files').set_input_files({**image,'name':'gallery.png'})
        self.page.locator('[data-photo-caption]').fill('توضیح تصویر گالری')
        self.screenshot('management-news-editor.png')
        self.page.get_by_role('button',name='ذخیرهٔ خبر',exact=True).click()
        expect(self.page.locator('.management-table')).to_contain_text('خبر جدید از پنل اختصاصی')
        articles=self.request('news/?search='+quote('خبر جدید از پنل اختصاصی')).json()['results']
        self.assertEqual(len(articles),1)
        article=articles[0]
        self.assertEqual(len(article['images']),1)
        self.assertIn('<p>',article['body'])
        self.visit(f'/admin/news/{article["id"]}/edit/')
        self.page.locator('#remove-cover').check()
        self.page.locator('[data-photo-remove]').click()
        self.page.get_by_role('button',name='ذخیرهٔ خبر',exact=True).click()
        expect(self.page.get_by_role('heading',name='خبرها و اطلاعیه‌ها',exact=True)).to_be_visible()
        updated=self.request(f'news/{article["id"]}/').json()
        self.assertFalse(updated['cover'])
        self.assertEqual(updated['images'],[])
        self.page.locator(f'[data-delete="{article["id"]}"]').click()
        self.page.locator('#confirm-submit').click()
        expect(self.page.locator('.management-table')).not_to_contain_text('خبر جدید از پنل اختصاصی')
        self.assertEqual(self.request(f'news/{article["id"]}/').status,404)
        self.assertFalse(self.errors,self.errors)

    def test_program_creation_visual_form_builder_and_public_form(self):
        from playwright.sync_api import expect
        self.login()
        self.visit('/admin/programs/new/')
        self.page.locator('#program-title').fill('اردوی جدید از پنل مدیریت')
        self.page.locator('#program-kind').select_option('camp')
        self.page.locator('#program-description').fill('توضیحات برنامهٔ آزمایشی')
        self.page.locator('#program-price').fill('۲۵۰۰۰۰')
        self.page.locator('#program-capacity').fill('20')
        self.page.locator('#program-status').select_option('published')
        self.page.locator('#program-login').uncheck()
        self.page.locator('#program-poster').set_input_files({'name':'poster.png','mimeType':'image/png','buffer':image_upload().read()})
        self.page.get_by_role('button',name='ذخیره و تنظیم فرم',exact=True).click()
        expect(self.page.get_by_role('heading',name='فرم اختصاصی ثبت‌نام',exact=True)).to_be_visible()
        program_id=self.page.url.split('/programs/')[1].split('/')[0]
        self.page.locator('#new-field-kind').select_option('integer')
        self.page.get_by_role('button',name='افزودن فیلد',exact=False).click()
        self.page.locator('#builder-label-0').fill('سن شرکت‌کننده')
        self.page.locator('#new-field-kind').select_option('select')
        self.page.get_by_role('button',name='افزودن فیلد',exact=False).click()
        self.page.locator('#builder-label-1').fill('نوع غذا')
        self.page.locator('#builder-choices-1').fill('عادی\nگیاهی')
        self.page.locator('#new-field-kind').select_option('file')
        self.page.get_by_role('button',name='افزودن فیلد',exact=False).click()
        self.page.locator('#builder-label-2').fill('رضایت‌نامه')
        self.page.locator('[data-field-index="2"] [data-property="required"]').uncheck()
        self.page.locator('[data-field-index="2"] [data-edit-field]').evaluate('(element) => element.click()')
        self.page.locator('[data-field-index="2"] [data-move="up"]').evaluate('(element) => element.click()')
        self.page.locator('#new-field-kind').select_option('phone'); self.page.locator('#add-field').click()
        self.page.locator('#builder-label-3').fill('موبایل پیگیری'); self.page.locator('#system-role-3').select_option('registrant_mobile')
        with self.page.expect_response(lambda response:'/form-fields/' in response.url and response.request.method=='PUT') as saved:
            self.page.get_by_role('button',name='ذخیرهٔ فرم ثبت‌نام',exact=True).click()
        self.assertEqual(saved.value.status,200,saved.value.text())
        self.screenshot('management-form-builder.png')
        self.page.set_viewport_size({'width':390,'height':844})
        self.assertFalse(self.page.evaluate('document.documentElement.scrollWidth > innerWidth'))
        self.screenshot('management-form-builder-mobile.png')
        program=self.request(f'programs/{program_id}/').json()
        self.assertEqual([field['kind'] for field in program['fields']],['integer','file','select','phone'])
        self.assertEqual(program['price'],'250000')
        self.assertEqual(self.request(f'programs/{program_id}/',method='patch',data={'registration_open':True}).status,200)
        self.page.goto(self.live_server_url+f'/programs/{program_id}/register/')
        expect(self.page.get_by_label('سن شرکت‌کننده',exact=False)).to_be_visible()
        expect(self.page.get_by_label('رضایت‌نامه',exact=False)).to_be_visible()
        original_fields=program['fields']
        self.visit(f'/admin/programs/{program_id}/form/')
        expect(self.page.locator('[data-field-index="0"] [data-property="key"]')).to_have_attribute('readonly','')
        self.page.locator('#builder-label-0').fill('سن شرکت‌کننده (سال)')
        self.page.locator('[data-field-index="1"] [data-remove]').evaluate('(element) => element.click()')
        self.page.locator('[data-field-index="1"] [data-move="up"]').evaluate('(element) => element.click()')
        with self.page.expect_response(lambda response:'/form-fields/' in response.url and response.request.method=='PUT') as updated:
            self.page.get_by_role('button',name='ذخیرهٔ فرم ثبت‌نام',exact=True).click()
        self.assertEqual(updated.value.status,200,updated.value.text())
        payload=updated.value.request.post_data_json
        self.assertEqual(payload['deleted_ids'],[original_fields[1]['id']])
        fields=updated.value.json()
        self.assertEqual([(field['id'],field['key']) for field in fields],
                         [(original_fields[index]['id'],original_fields[index]['key']) for index in [2,0,3]])
        self.page.goto(self.live_server_url+f'/programs/{program_id}/register/')
        expect(self.page.get_by_label('سن شرکت‌کننده (سال)',exact=False)).to_be_visible()
        expect(self.page.get_by_label('رضایت‌نامه',exact=False)).to_have_count(0)
        self.visit(f'/admin/programs/{program_id}/form/')
        self.page.locator('#add-page').click()
        self.page.locator('.builder-page-tab').last.click()
        # Base page + newly added page; existing question identities are kept.
        self.page.locator('#new-field-kind').select_option('rules')
        self.page.locator('#add-field').click()
        self.page.locator('#builder-label-5').fill('قوانین نمونه')
        self.page.locator('#builder-content-5').fill('پاراگراف اول قوانین\n\nپاراگراف دوم قوانین')
        self.page.locator('#new-field-kind').select_option('acceptance')
        self.page.locator('#add-field').click()
        self.page.locator('#builder-label-6').fill('پذیرش قوانین نمونه')
        self.page.locator('#builder-rules-6').select_option(label='قوانین نمونه')
        self.page.locator('#new-field-kind').select_option('static_text')
        self.page.locator('#add-field').click()
        self.page.locator('#builder-label-7').fill('راهنمای برنامه')
        self.page.locator('#builder-content-7').fill('راهنمای مرحله دوم\n\nمتن ثابت دیگر')
        self.page.locator('[data-page-to="2"]').evaluate("""(element) => {
            const option = [...element.options].find(item => item.textContent.trim() === 'مرحله ۲');
            if (option) { element.value = option.value; element.dispatchEvent(new Event('change', {bubbles: true})); }
        }""")
        self.page.locator('[data-page-move="up"]').nth(1).evaluate('(element) => element.click()')
        self.page.locator('[data-page-move="down"]').first.evaluate('(element) => element.click()')
        self.page.get_by_role('button',name='پیش‌نمایش فرم',exact=True).click()
        preview=self.page.locator('#builder-preview-fields')
        before=self.request('registrations/').json()['count']
        preview.get_by_label('نوع غذا',exact=False).select_option('عادی')
        preview.get_by_label('موبایل پیگیری',exact=False).fill('09123456789')
        preview.get_by_role('button',name='مرحله بعد',exact=True).click()
        preview.get_by_label('پذیرش قوانین نمونه',exact=False).check()
        preview.get_by_label('سن شرکت‌کننده (سال)',exact=False).fill('14')
        preview.get_by_role('button',name='مرحله بعد',exact=True).click()
        preview.get_by_role('button',name='ثبت‌نام نهایی',exact=False).click()
        expect(preview.locator('[data-preview-result]')).to_contain_text('هیچ ثبت‌نامی ایجاد نشد')
        self.assertEqual(self.request('registrations/').json()['count'],before)
        self.page.get_by_role('button',name='بستن',exact=True).click()
        with self.page.expect_response(lambda response:'/form-fields/' in response.url and response.request.method=='PUT') as staged:
            self.page.get_by_role('button',name='ذخیرهٔ فرم ثبت‌نام',exact=True).click()
        self.assertEqual(staged.value.status,200,staged.value.text())
        saved_fields=staged.value.json()
        self.assertEqual(sum(field['kind']=='page_break' for field in saved_fields),2)
        for original in [original_fields[0],original_fields[2]]:
            self.assertTrue(any(field['id']==original['id'] and field['key']==original['key'] for field in saved_fields))
        self.screenshot('management-multistep-preview.png')
        # Removing a page boundary merges its questions; it does not remove them.
        self.page.locator('[data-field-index="3"] [data-remove]').evaluate('(element) => element.click()')
        with self.page.expect_response(lambda response:'/form-fields/' in response.url and response.request.method=='PUT') as merged:
            self.page.get_by_role('button',name='ذخیرهٔ فرم ثبت‌نام',exact=True).click()
        self.assertEqual(merged.value.status,200,merged.value.text())
        self.assertEqual(sum(field['kind']=='page_break' for field in merged.value.json()),1)
        expect(preview.get_by_role('button',name='مرحله بعد',exact=True)).not_to_be_visible()
        self.assertFalse(self.errors,self.errors)

    def test_private_receipt_approval_and_registration_details(self):
        from playwright.sync_api import expect
        self.login()
        self.visit(f'/admin/payments/{self.payment.pk}/')
        expect(self.page.locator('#receipt-preview img')).to_have_attribute('src',re.compile(r'^blob:'))
        self.screenshot('management-receipt-review.png')
        self.page.locator('#review-note').fill('واریز بررسی و تأیید شد.')
        self.page.get_by_role('button',name='تأیید رسید',exact=True).click()
        self.page.locator('#confirm-submit').click()
        expect(self.page.get_by_role('heading',name='نتیجهٔ بررسی',exact=True)).to_be_visible()
        registration=self.request(f'registrations/{self.registration_id}/').json()
        self.assertEqual(registration['status'],'confirmed')
        self.assertEqual(registration['payments'][0]['status'],'approved')
        self.visit(f'/admin/registrations/{self.registration_id}/')
        expect(self.page.get_by_role('button',name='لغو ثبت‌نام',exact=True)).to_have_count(0)
        with self.page.expect_download() as downloaded:
            self.page.get_by_role('button',name='دریافت consent.png',exact=False).click()
        self.assertEqual(downloaded.value.suggested_filename,'consent.png')
        self.assertFalse(self.errors,self.errors)

    def test_receipt_rejection_cancellation_and_payment_settings(self):
        from playwright.sync_api import expect
        self.login()
        self.visit(f'/admin/payments/{self.payment.pk}/')
        self.page.locator('#review-note').fill('رسید خوانا نیست.')
        self.page.get_by_role('button',name='رد رسید',exact=True).click()
        self.page.locator('#confirm-submit').click()
        expect(self.page.get_by_role('heading',name='نتیجهٔ بررسی',exact=True)).to_be_visible()
        self.assertEqual(self.request(f'payments/{self.payment.pk}/').json()['status'],'rejected')
        self.visit(f'/admin/registrations/{self.registration_id}/')
        self.page.locator('#decision-reason').select_option('ineligible')
        self.page.get_by_role('button',name='لغو با دلیل',exact=True).click()
        expect(self.page.locator('#toast')).to_contain_text('تصمیم مدیر ثبت شد')
        cancelled=self.request(f'registrations/{self.registration_id}/').json()
        self.assertEqual(cancelled['status'],'cancelled')
        status_card=self.page.locator('section.management-card').filter(has_text='وضعیت ثبت‌نام')
        expect(status_card.get_by_text('لغوشده',exact=True)).to_be_visible()
        self.visit('/admin/settings/')
        self.page.locator('#card-number').fill('۶۰۳۷۹۹۱۲۳۴۵۶۷۸۹۰')
        self.page.locator('#card-holder').fill('صاحب کارت آزمایشی')
        self.page.locator('#payment-instructions').fill('راهنمای پرداخت آزمایشی')
        self.page.get_by_role('button',name='ذخیرهٔ تنظیمات پرداخت',exact=True).click()
        expect(self.page.locator('#toast')).to_contain_text('تنظیمات پرداخت ذخیره شد')
        self.assertEqual(self.request('payment-settings/').json()['card_number'],'6037991234567890')
        self.screenshot('management-payment-settings.png')
        self.assertFalse(self.errors,self.errors)

    def test_session_auth_shared_across_tabs(self):
        from playwright.sync_api import expect
        first=self.page
        second=self.context.new_page()
        second.goto(self.live_server_url+'/programs/')
        expect(second.locator('#auth-nav a[href="/login/"]')).to_be_visible()
        first.goto(self.live_server_url+'/login/')
        first.locator('[name=username]').fill('member')
        first.locator('[name=password]').fill('Member-Strong-4729!')
        first.locator('#auth-form button[type=submit]').click()
        expect(first.locator('#auth-nav a[href="/account/"]')).to_have_text('member')
        expect(second.locator('#auth-nav a[href="/account/"]')).to_have_text('member')
        third=self.context.new_page()
        third.goto(self.live_server_url+'/account/')
        expect(third.locator('#auth-nav a[href="/account/"]')).to_have_text('member')
        third.reload()
        expect(third.locator('#auth-nav a[href="/account/"]')).to_have_text('member')
        self.assertIsNone(first.evaluate("sessionStorage.getItem('marefat:auth')"))
        first.locator('#logout-button').click()
        expect(second.locator('#auth-nav a[href="/login/"]')).to_be_visible()
        expect(third.locator('#auth-nav a[href="/login/"]')).to_be_visible()
        # Log in again, then remove the shared cookie to simulate expiry.
        first.goto(self.live_server_url+'/login/')
        first.locator('[name=username]').fill('member')
        first.locator('[name=password]').fill('Member-Strong-4729!')
        first.locator('#auth-form button[type=submit]').click()
        expect(second.locator('#auth-nav a[href="/account/"]')).to_be_visible()
        self.context.clear_cookies(name='sessionid')
        second.evaluate("window.dispatchEvent(new Event('focus'))")
        expect(second.locator('#auth-nav a[href="/login/"]')).to_be_visible()
        self.assertEqual(second.request.get(self.live_server_url+'/api/v1/auth/me/').status,401)
        second.set_viewport_size({'width':375,'height':812})
        second.goto(self.live_server_url+f'/programs/{self.program.pk}/register/')
        expect(second.locator('form[data-registration-form], #registration-form')).to_be_visible()
        self.assertEqual(second.evaluate('document.documentElement.scrollWidth<=innerWidth'),True)
        self.assertFalse(self.errors)
