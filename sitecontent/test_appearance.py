from copy import deepcopy

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase
from rest_framework.test import APIClient

from .appearance import defaults
from .models import TemplateSettings


class AppearanceInfrastructureTests(TestCase):
    def test_hero_buttons_validate_and_preserve_settings(self):
        data = defaults()
        data['homepage'].reverse()
        data['homepage'][0]['enabled'] = False
        hero = next(item for item in data['homepage'] if item['id'] == 'hero')
        hero.pop('buttons')  # Existing settings remain compatible.
        TemplateSettings.objects.create(pk=1, homepage=data['homepage'], header=data['header'], footer=data['footer'])
        self.client.force_authenticate(self.manager)
        default = self.client.get('/api/v1/appearance/').data
        self.assertEqual(next(s for s in default['homepage'] if s['id'] == 'hero')['buttons']['primary']['url'], '/programs/')
        buttons = {'primary': {'title': 'برنامه تازه', 'url': '/news/'}, 'secondary': {'title': 'پیوند بیرونی', 'url': 'https://example.com/'}}
        result = self.client.patch('/api/v1/appearance/homepage/', {'hero_buttons': buttons}, format='json')
        self.assertEqual(result.status_code, 200, result.data)
        saved = TemplateSettings.objects.get(pk=1)
        self.assertEqual([s['id'] for s in saved.homepage], [s['id'] for s in data['homepage']])
        self.assertFalse(saved.homepage[0]['enabled'])
        self.assertEqual(saved.header, data['header'])
        self.assertEqual(saved.footer, data['footer'])
        self.assertEqual(next(s for s in saved.homepage if s['id'] == 'hero')['buttons'], buttons)
        for invalid in ('javascript:alert(1)', '//example.com/', 'data:text/html,x'):
            bad = deepcopy(buttons)
            bad['primary']['url'] = invalid
            self.assertEqual(self.client.patch('/api/v1/appearance/homepage/', {'hero_buttons': bad}, format='json').status_code, 400)
        bad = deepcopy(buttons)
        bad['primary']['title'] = '<script>x</script>'
        self.assertEqual(self.client.patch('/api/v1/appearance/homepage/', {'hero_buttons': bad}, format='json').status_code, 400)
        self.client.force_authenticate(get_user_model().objects.create_user(username='no-hero-button-permission', is_staff=True))
        self.assertEqual(self.client.patch('/api/v1/appearance/homepage/', {'hero_buttons': buttons}, format='json').status_code, 403)

    def test_homepage_hero_upload_reset_and_permissions(self):
        import tempfile
        from django.test import override_settings
        from core.testing import image_upload
        data = defaults()
        data['homepage'].reverse()
        data['homepage'][0]['enabled'] = False
        TemplateSettings.objects.create(pk=1, homepage=data['homepage'], header=data['header'], footer=data['footer'])
        staff = get_user_model().objects.create_user(username='no-hero-permission', is_staff=True)
        self.client.force_authenticate(staff)
        self.assertEqual(self.client.post('/api/v1/appearance/homepage/hero-image/', {'image': image_upload()}, format='multipart').status_code, 403)
        self.client.force_authenticate(self.manager)
        with tempfile.TemporaryDirectory() as directory, override_settings(MEDIA_ROOT=directory):
            result = self.client.post('/api/v1/appearance/homepage/hero-image/', {'image': image_upload()}, format='multipart')
            self.assertEqual(result.status_code, 200, result.data)
            self.assertIn('/media/appearance/hero/', result.data['hero_image'])
            saved = TemplateSettings.objects.get(pk=1)
            self.assertEqual([s['id'] for s in saved.homepage], [s['id'] for s in data['homepage']])
            self.assertFalse(saved.homepage[0]['enabled'])
            self.assertEqual(saved.header, data['header'])
            self.assertEqual(saved.footer, data['footer'])
            self.assertEqual(self.client.get('/').context['appearance']['hero_image'], result.data['hero_image'])
            result = self.client.delete('/api/v1/appearance/homepage/hero-image/')
            self.assertEqual(result.status_code, 200)
            self.assertEqual(result.data['hero_image'], result.data['default_hero_image'])
            self.assertNotIn('image', next(s for s in TemplateSettings.objects.get(pk=1).homepage if s['id'] == 'hero'))

    def test_hero_slides_persist_order_delete_and_empty_text(self):
        self.client.force_authenticate(self.manager)
        hero = next(item for item in defaults()['homepage'] if item['id'] == 'hero')
        first = deepcopy(hero['slides'][0])
        second = deepcopy(first)
        second['id'] = 'slide-2'
        second['title'] = ''
        second['subtitle'] = ''
        second['description'] = ''
        second['buttons'] = []
        payload = [second, first]
        response = self.client.patch('/api/v1/appearance/homepage/', {
            'hero_slides': payload,
            'hero_slider': {'autoplay': False, 'duration': 10, 'transition': 'slide', 'arrows': False, 'indicators': True},
        }, format='json')
        self.assertEqual(response.status_code, 200, response.data)
        stored = next(item for item in TemplateSettings.objects.get(pk=1).homepage if item['id'] == 'hero')
        self.assertEqual([item['id'] for item in stored['slides']], ['slide-2', 'slide-1'])
        self.assertEqual(stored['slides'][0]['title'], '')
        self.assertEqual(stored['slider']['transition'], 'slide')
        response = self.client.patch('/api/v1/appearance/homepage/', {'hero_slides': [first]}, format='json')
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(len(next(item for item in response.data['homepage'] if item['id'] == 'hero')['slides']), 1)

    def test_hero_slide_delete_is_independent_and_keeps_other_settings_and_files(self):
        self.client.force_authenticate(self.manager)
        data = defaults()
        hero = next(item for item in data['homepage'] if item['id'] == 'hero')
        hero['slides'][0]['image'] = 'appearance/hero/slides/0123456789abcdef0123456789abcdef.jpg'
        hero['slides'].append({**deepcopy(hero['slides'][0]), 'id': 'slide-2', 'title': 'دوم'})
        TemplateSettings.objects.create(pk=1, homepage=data['homepage'], header=data['header'], footer=data['footer'])
        response = self.client.delete('/api/v1/appearance/homepage/hero-slide/?slide_id=slide-1')
        self.assertEqual(response.status_code, 200, response.data)
        stored = next(item for item in TemplateSettings.objects.get(pk=1).homepage if item['id'] == 'hero')
        self.assertEqual([item['id'] for item in stored['slides']], ['slide-2'])
        self.assertEqual(stored['slides'][0]['image'], 'appearance/hero/slides/0123456789abcdef0123456789abcdef.jpg')
        self.assertEqual(TemplateSettings.objects.get(pk=1).header, data['header'])
        self.assertEqual(self.client.delete('/api/v1/appearance/homepage/hero-slide/?slide_id=missing').status_code, 404)

    def test_hero_slide_delete_requires_permission(self):
        self.client.force_authenticate(get_user_model().objects.create_user(username='no-slide-delete', is_staff=True))
        self.assertEqual(self.client.delete('/api/v1/appearance/homepage/hero-slide/?slide_id=slide-1').status_code, 403)

    def test_public_hero_exposes_legacy_slide_and_inactive_slides_without_defaults(self):
        data = defaults()
        hero = next(item for item in data['homepage'] if item['id'] == 'hero')
        hero['slides'][0]['enabled'] = False
        hero['slides'].append({**deepcopy(hero['slides'][0]), 'id': 'slide-2', 'enabled': False, 'title': '', 'subtitle': '', 'description': '', 'buttons': []})
        TemplateSettings.objects.create(pk=1, homepage=data['homepage'], header=data['header'], footer=data['footer'])
        response = self.client.get('/')
        self.assertEqual(response.status_code, 200)
        public_hero = next(item for item in response.context['appearance']['homepage'] if item['id'] == 'hero')
        self.assertEqual(len(public_hero['slides']), 2)
        self.assertFalse(any(item['enabled'] for item in public_hero['slides']))
        self.assertEqual(public_hero['slides'][1]['title'], '')
        self.assertIn('image_url', public_hero['slides'][0])

    def test_hero_slide_image_upload_is_validated_and_permissioned(self):
        import tempfile
        from django.test import override_settings
        from core.testing import image_upload
        self.client.force_authenticate(get_user_model().objects.create_user(username='no-slide-permission', is_staff=True))
        self.assertEqual(self.client.post('/api/v1/appearance/homepage/hero-slide-image/', {'image': image_upload(), 'slide_id': 'slide-1', 'variant': 'desktop'}, format='multipart').status_code, 403)
        self.client.force_authenticate(self.manager)
        with tempfile.TemporaryDirectory() as directory, override_settings(MEDIA_ROOT=directory):
            response = self.client.post('/api/v1/appearance/homepage/hero-slide-image/', {'image': image_upload('slide.png'), 'slide_id': 'slide-1', 'variant': 'desktop'}, format='multipart')
            self.assertEqual(response.status_code, 200, response.data)
            hero = next(item for item in TemplateSettings.objects.get(pk=1).homepage if item['id'] == 'hero')
            self.assertIn('appearance/hero/slides/', hero['slides'][0]['image'])

    def test_homepage_counts_preserve_other_settings_and_validate(self):
        data = defaults()
        data['homepage'].reverse()
        data['homepage'][0]['enabled'] = False
        data['homepage'][1]['title'] = 'عنوان قبلی'
        TemplateSettings.objects.create(pk=1, homepage=data['homepage'], header=data['header'], footer=data['footer'])
        self.client.force_authenticate(self.manager)
        response = self.client.patch('/api/v1/appearance/homepage/', {'counts': {'news': 3, 'programs': 5, 'gallery': 8}}, format='json')
        self.assertEqual(response.status_code, 200, response.data)
        stored = TemplateSettings.objects.get(pk=1)
        self.assertEqual([s['id'] for s in stored.homepage], [s['id'] for s in data['homepage']])
        self.assertFalse(stored.homepage[0]['enabled'])
        self.assertEqual(stored.homepage[1]['title'], 'عنوان قبلی')
        self.assertEqual(stored.header, data['header'])
        self.assertEqual(stored.footer, data['footer'])
        self.assertEqual({s['id']: s['count'] for s in stored.homepage if 'count' in s}, {'news': 3, 'programs': 5, 'gallery': 8})
        public = self.client.get('/')
        self.assertEqual(next(s for s in public.context['appearance']['homepage'] if s['id'] == 'gallery')['count'], 8)
        for value in (0, 9, True, 1.5, '3'):
            self.assertEqual(self.client.patch('/api/v1/appearance/homepage/', {'counts': {'news': value}}, format='json').status_code, 400)
        self.assertEqual(self.client.patch('/api/v1/appearance/homepage/', {'counts': {'hero': 1}}, format='json').status_code, 400)
        self.client.force_authenticate(get_user_model().objects.create_user(username='no-count-permission', is_staff=True))
        self.assertEqual(self.client.patch('/api/v1/appearance/homepage/', {'counts': {'news': 2}}, format='json').status_code, 403)

    def test_homepage_description_preserves_old_settings(self):
        original = defaults()
        original['homepage'].reverse()
        for section in original['homepage']:
            section.pop('description', None)
        original['homepage'][0]['enabled'] = False
        TemplateSettings.objects.create(pk=1, homepage=original['homepage'], header=original['header'], footer=original['footer'])
        self.client.force_authenticate(self.manager)
        response = self.client.patch('/api/v1/appearance/homepage/', {'descriptions': {'news': 'توضیح تازه'}}, format='json')
        self.assertEqual(response.status_code, 200, response.data)
        saved = TemplateSettings.objects.get(pk=1)
        self.assertEqual([s['id'] for s in saved.homepage], [s['id'] for s in original['homepage']])
        self.assertFalse(saved.homepage[0]['enabled'])
        self.assertEqual(next(s for s in saved.homepage if s['id'] == 'news')['description'], 'توضیح تازه')
        self.assertEqual(saved.header, original['header'])
        self.assertEqual(saved.footer, original['footer'])
        for description in ('<script>x</script>', 'x' * 401):
            self.assertEqual(self.client.patch('/api/v1/appearance/homepage/', {'descriptions': {'news': description}}, format='json').status_code, 400)
        self.assertEqual(self.client.patch('/api/v1/appearance/homepage/', {'descriptions': {'quick': 'نامعتبر'}}, format='json').status_code, 400)

    def setUp(self):
        self.client = APIClient()
        self.manager = get_user_model().objects.create_user(username='appearance-manager', is_staff=True)
        self.manager.user_permissions.add(Permission.objects.get(content_type__app_label='sitecontent', codename='change_templatesettings'))

    def test_defaults_and_independent_region_save(self):
        self.client.force_authenticate(self.manager)
        initial = self.client.get('/api/v1/appearance/').data
        self.assertEqual(initial['header'], defaults()['header'])
        header = deepcopy(initial['header'])
        header['title'] = 'New title'
        self.assertEqual(self.client.patch('/api/v1/appearance/header/', header, format='json').status_code, 200)
        home = deepcopy(initial['homepage'])
        home[0]['enabled'] = False
        self.assertEqual(self.client.patch('/api/v1/appearance/homepage/', home, format='json').status_code, 200)
        obj = TemplateSettings.objects.get(pk=1)
        self.assertEqual(obj.header, header)
        self.assertEqual(obj.homepage, home)
        self.assertIsNone(obj.footer)

    def test_permission_and_invalid_url(self):
        self.assertIn(self.client.get('/api/v1/appearance/').status_code, (401, 403))
        staff = get_user_model().objects.create_user(username='staff', is_staff=True)
        self.client.force_authenticate(staff)
        self.assertEqual(self.client.patch('/api/v1/appearance/header/', defaults()['header'], format='json').status_code, 403)
        self.client.force_authenticate(self.manager)
        header = defaults()['header']
        header['menu'][0]['url'] = 'javascript:alert(1)'
        self.assertEqual(self.client.patch('/api/v1/appearance/header/', header, format='json').status_code, 400)
        self.assertFalse(TemplateSettings.objects.exists())

    def test_header_menu_persists_and_public_render_is_escaped(self):
        self.client.force_authenticate(self.manager)
        header = defaults()['header']
        header['title'] = 'نام تازه'
        header['menu'][0]['enabled'] = False
        header['menu'].append({'id': 'custom-link', 'title': 'پیوند تازه', 'url': 'https://example.com/path', 'system': False, 'enabled': True})
        header['button'] = {'title': 'برنامه‌ها', 'url': '/programs/', 'enabled': True}
        header['menu'].reverse()
        self.assertEqual(self.client.patch('/api/v1/appearance/header/', header, format='json').status_code, 200)
        self.assertEqual(self.client.get('/api/v1/appearance/').data['header'], header)
        public = self.client.get('/')
        self.assertContains(public, 'نام تازه')
        self.assertContains(public, 'https://example.com/path')
        self.assertNotContains(public, 'data-template-item="home"')
        self.assertContains(public, 'id="auth-nav"')
        header['title'] = '<script>alert(1)</script>'
        self.assertEqual(self.client.patch('/api/v1/appearance/header/', header, format='json').status_code, 400)

    def test_system_menu_items_cannot_be_removed_or_impersonated(self):
        self.client.force_authenticate(self.manager)
        header = defaults()['header']
        header['menu'].pop()
        self.assertEqual(self.client.patch('/api/v1/appearance/header/', header, format='json').status_code, 400)
        self.assertFalse(TemplateSettings.objects.exists())

    def test_logo_permission_and_upload(self):
        from core.testing import image_upload
        staff = get_user_model().objects.create_user(username='other-staff', is_staff=True)
        self.client.force_authenticate(staff)
        self.assertEqual(self.client.post('/api/v1/appearance/header/logo/', {'image': image_upload()}, format='multipart').status_code, 403)
        self.client.force_authenticate(self.manager)
        # Keep test uploads outside the project's real media directory.
        import tempfile
        from django.test import override_settings
        with tempfile.TemporaryDirectory() as directory, override_settings(MEDIA_ROOT=directory):
            result = self.client.post('/api/v1/appearance/header/logo/', {'image': image_upload()}, format='multipart')
            self.assertEqual(result.status_code, 200)
            self.assertIn('/appearance/', result.data['header_logo'])
            self.assertEqual(self.client.delete('/api/v1/appearance/header/logo/').status_code, 200)

    def test_footer_settings_render_and_keep_header(self):
        self.client.force_authenticate(self.manager)
        header = defaults()['header']
        header['title'] = 'عنوان نگهداری شده'
        self.client.patch('/api/v1/appearance/header/', header, format='json')
        footer = defaults()['footer']
        footer['columns'].append({'id':'extra', 'title':'پیوندهای تازه', 'enabled':True, 'links':[{'id':'link1','title':'لینک تست','url':'/news/','enabled':True}]})
        footer['columns'][0]['enabled'] = False
        footer['address'] = 'نشانی تازه'
        footer['socials'] = [{'id':'social1','title':'شبکه اجتماعی','url':'https://example.com/','enabled':True}]
        result = self.client.patch('/api/v1/appearance/footer/', footer, format='json')
        self.assertEqual(result.status_code, 200, result.data)
        self.assertEqual(result.data['header'], header)
        response = self.client.get('/')
        self.assertContains(response, 'پیوندهای تازه')
        self.assertContains(response, 'نشانی تازه')
        self.assertNotContains(response, 'data-template-column="community"')
        self.assertContains(response, 'https://example.com/')
        self.assertEqual(response.content.decode().count('id="contact"'), 1)
        footer['columns'][0]['links'][0]['url'] = 'javascript:alert(1)'
        self.assertEqual(self.client.patch('/api/v1/appearance/footer/', footer, format='json').status_code, 400)

    def test_footer_supports_dynamic_columns_and_public_contact_socials(self):
        self.client.force_authenticate(self.manager)
        footer = deepcopy(defaults()['footer'])
        footer['columns'] = [
            {'id': f'column-{index}', 'title': f'ستون {index}', 'enabled': True, 'links': []}
            for index in range(5)
        ]
        footer['address'] = 'نشانی مسجد'
        footer['phone'] = '۰۹۱۲'
        footer['phone_url'] = 'tel:+98912'
        footer['socials'] = [{'id': 'social', 'title': 'شبکه', 'url': 'https://example.com/', 'enabled': True}]
        response = self.client.patch('/api/v1/appearance/footer/', footer, format='json')
        self.assertEqual(response.status_code, 200, response.data)
        self.client.force_authenticate(None)
        page = self.client.get('/')
        self.assertContains(page, 'نشانی مسجد')
        self.assertContains(page, 'شبکه')
        self.assertContains(page, 'data-template-column="column-4"')

    def test_footer_requires_appearance_permission(self):
        self.client.force_authenticate(get_user_model().objects.create_user(username='unprivileged', is_staff=True))
        self.assertEqual(self.client.patch('/api/v1/appearance/footer/', defaults()['footer'], format='json').status_code, 403)

    def test_homepage_visibility_preserves_existing_settings_and_public_news(self):
        self.client.force_authenticate(self.manager)
        settings = defaults()
        sections = settings['homepage']
        self.assertTrue(all(section['enabled'] for section in sections))
        sections.reverse()
        sections[0]['title'] = 'عنوان ذخیره‌شده'
        TemplateSettings.objects.create(pk=1, homepage=sections, header=settings['header'])
        flags = {section['id']: section['id'] != 'news' for section in sections}
        response = self.client.patch('/api/v1/appearance/homepage/', {'visibility': flags}, format='json')
        self.assertEqual(response.status_code, 200, response.data)
        saved = TemplateSettings.objects.get(pk=1)
        self.assertEqual([item['id'] for item in saved.homepage], [item['id'] for item in sections])
        self.assertEqual(saved.homepage[0]['title'], 'عنوان ذخیره‌شده')
        self.assertEqual(saved.header, settings['header'])
        self.assertFalse(next(item for item in saved.homepage if item['id'] == 'news')['enabled'])
        self.assertEqual(self.client.get('/news/').status_code, 200)
        self.assertContains(self.client.get('/'), '"enabled": false')
        flags['news'] = 'false'
        self.assertEqual(self.client.patch('/api/v1/appearance/homepage/', {'visibility': flags}, format='json').status_code, 400)
        self.client.force_authenticate(get_user_model().objects.create_user(username='no-permission', is_staff=True))
        self.assertEqual(self.client.patch('/api/v1/appearance/homepage/', {'visibility': flags}, format='json').status_code, 403)

    def test_homepage_reorder_preserves_visibility_and_other_regions(self):
        self.client.force_authenticate(self.manager)
        data = defaults()
        data['homepage'][2]['enabled'] = False
        data['homepage'][3]['title'] = 'عنوان سفارشی'
        TemplateSettings.objects.create(pk=1, homepage=data['homepage'], header=data['header'], footer=data['footer'])
        order = [section['id'] for section in reversed(data['homepage'])]
        response = self.client.patch('/api/v1/appearance/homepage/', {'order': order}, format='json')
        self.assertEqual(response.status_code, 200, response.data)
        saved = TemplateSettings.objects.get(pk=1)
        self.assertEqual([item['id'] for item in saved.homepage], order)
        self.assertFalse(next(item for item in saved.homepage if item['id'] == 'quick')['enabled'])
        self.assertEqual(next(item for item in saved.homepage if item['id'] == 'news')['title'], 'عنوان سفارشی')
        self.assertEqual(saved.header, data['header'])
        self.assertEqual(saved.footer, data['footer'])
        self.assertEqual(self.client.get('/api/v1/appearance/').data['homepage'], saved.homepage)
        self.assertEqual(self.client.patch('/api/v1/appearance/homepage/', {'order': order[:-1] + order[:1]}, format='json').status_code, 400)
        self.client.force_authenticate(get_user_model().objects.create_user(username='no-order-permission', is_staff=True))
        self.assertEqual(self.client.patch('/api/v1/appearance/homepage/', {'order': order}, format='json').status_code, 403)

    def test_homepage_title_updates_preserve_other_settings(self):
        data = defaults()
        data['homepage'].reverse()
        data['homepage'][0]['enabled'] = False
        TemplateSettings.objects.create(pk=1, homepage=data['homepage'], header=data['header'], footer=data['footer'])
        self.client.force_authenticate(self.manager)
        result = self.client.patch('/api/v1/appearance/homepage/', {'titles': {'news': 'تازه‌های کانون'}}, format='json')
        self.assertEqual(result.status_code, 200, result.data)
        stored = TemplateSettings.objects.get(pk=1)
        self.assertEqual([item['id'] for item in stored.homepage], [item['id'] for item in data['homepage']])
        self.assertFalse(stored.homepage[0]['enabled'])
        self.assertEqual(next(item for item in stored.homepage if item['id'] == 'news')['title'], 'تازه‌های کانون')
        self.assertEqual(stored.header, data['header'])
        self.assertEqual(stored.footer, data['footer'])
        homepage = self.client.get('/')
        self.assertEqual(next(item for item in homepage.context['appearance']['homepage'] if item['id'] == 'news')['title'], 'تازه‌های کانون')
        for title in ('', '<script>alert(1)</script>', 'x' * 101):
            self.assertEqual(self.client.patch('/api/v1/appearance/homepage/', {'titles': {'news': title}}, format='json').status_code, 400)
        self.client.force_authenticate(get_user_model().objects.create_user(username='no-title-permission', is_staff=True))
        self.assertEqual(self.client.patch('/api/v1/appearance/homepage/', {'titles': {'news': 'نام'}}, format='json').status_code, 403)
