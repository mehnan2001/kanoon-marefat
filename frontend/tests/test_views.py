from django.test import SimpleTestCase
from django.urls import reverse


class FrontendRoutesTests(SimpleTestCase):
    def test_public_routes_serve_application_shell(self):
        paths=['/', '/programs/', '/programs/1/', '/programs/1/register/', '/news/', '/news/1/',
               '/gallery/', '/login/', '/signup/', '/track/', '/account/', '/registrations/11111111-1111-4111-8111-111111111111/']
        for path in paths:
            with self.subTest(path=path):
                response=self.client.get(path)
                self.assertEqual(response.status_code,200)
                self.assertContains(response,'lang="fa" dir="rtl"')
                self.assertContains(response,'/static/frontend/app.js')

    def test_frontend_does_not_capture_api_or_admin_routes(self):
        self.assertEqual(reverse('home'),'/')
        self.assertEqual(reverse('program-list'),'/api/v1/programs/')
        self.assertEqual(reverse('admin:index'),'/django-admin/')
        self.assertEqual(reverse('management-home'),'/admin/')
