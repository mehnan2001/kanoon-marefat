from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.urls import reverse
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase


class AuthTests(APITestCase):
    def setUp(self):
        cache.clear()

    def test_signup_login_profile_logout(self):
        response = self.client.post(reverse('auth-signup'), {
            'username': 'student', 'email': 'student@example.com', 'password': 'Some-Strong-Pass-2794!',
            'is_staff': True, 'is_superuser': True,
        })
        self.assertEqual(response.status_code, 201, response.data)
        user = get_user_model().objects.get(username='student')
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertTrue(user.check_password('Some-Strong-Pass-2794!'))
        self.client.credentials(HTTP_AUTHORIZATION='Token ' + response.data['token'])
        self.assertEqual(self.client.get(reverse('auth-me')).status_code, 200)
        response = self.client.patch(reverse('auth-me'), {'first_name': 'Ali', 'is_staff': True})
        self.assertEqual(response.status_code, 200)
        user.refresh_from_db()
        self.assertEqual(user.first_name, 'Ali')
        self.assertFalse(user.is_staff)
        self.assertEqual(self.client.post(reverse('auth-logout')).status_code, 204)
        self.assertFalse(Token.objects.filter(user=user).exists())
        self.assertEqual(self.client.get(reverse('auth-me')).status_code, 401)
        self.client.credentials()
        response = self.client.post(reverse('auth-login'), {'username': 'student', 'password': 'Some-Strong-Pass-2794!'})
        self.assertEqual(response.status_code, 200, response.data)

    def test_weak_password_and_invalid_login(self):
        response = self.client.post(reverse('auth-signup'), {'username': 'student', 'email': 'student@example.com', 'password': '123'})
        self.assertEqual(response.status_code, 400)
        self.assertFalse(get_user_model().objects.exists())
        self.assertEqual(self.client.post(reverse('auth-login'), {'username': 'missing', 'password': 'wrong'}).status_code, 400)

    def test_inactive_user_cannot_login(self):
        get_user_model().objects.create_user(username='blocked', password='Pass-2794!', is_active=False)
        response = self.client.post(reverse('auth-login'), {'username': 'blocked', 'password': 'Pass-2794!'})
        self.assertEqual(response.status_code, 400)

    def test_session_cookie_login_and_logout_without_token(self):
        from rest_framework.test import APIClient
        get_user_model().objects.create_user(username='session-user',password='Strong-Session-842!')
        browser=APIClient(enforce_csrf_checks=True)
        self.assertEqual(browser.post(reverse('auth-login'),{'username':'session-user','password':'Strong-Session-842!'}).status_code,403)
        browser.get('/login/')
        csrf=browser.cookies['csrftoken'].value
        result=browser.post(reverse('auth-login'),{'username':'session-user','password':'Strong-Session-842!'},HTTP_X_CSRFTOKEN=csrf)
        self.assertEqual(result.status_code,200)
        self.assertIn('sessionid',browser.cookies)
        self.assertTrue(browser.cookies['sessionid']['httponly'])
        self.assertEqual(browser.get(reverse('auth-me')).data['username'],'session-user')
        # A new tab shares the browser cookie jar, not per-tab JS credentials.
        tab=APIClient(enforce_csrf_checks=True);tab.cookies=browser.cookies
        self.assertEqual(tab.get(reverse('auth-me')).status_code,200)
        self.assertEqual(tab.post(reverse('auth-logout')).status_code,403)
        csrf=tab.cookies['csrftoken'].value
        self.assertEqual(tab.post(reverse('auth-logout'),HTTP_X_CSRFTOKEN=csrf).status_code,204)
        self.assertEqual(browser.get(reverse('auth-me')).status_code,401)
