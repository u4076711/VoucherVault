from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import ApiToken


class ConnectExtensionTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('alice', password='pass12345')
        self.client.login(username='alice', password='pass12345')

    def test_page_requires_login(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse('connect_extension')).status_code, 302)

    def test_page_renders(self):
        response = self.client.get(reverse('connect_extension'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'connect-btn')

    def test_token_endpoint_requires_post(self):
        self.assertEqual(self.client.get(reverse('connect_extension_token')).status_code, 405)

    def test_token_endpoint_creates_working_token(self):
        response = self.client.post(reverse('connect_extension_token'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Cache-Control'], 'no-store')
        data = response.json()
        token = ApiToken.authenticate(data['token'])
        self.assertIsNotNone(token)
        self.assertEqual(token.user, self.user)
        self.assertIsNotNone(token.expires_at)
        self.assertEqual(data['vault_url'], 'http://testserver')

    def test_token_is_not_in_the_url(self):
        url = reverse('connect_extension_token')
        response = self.client.post(url)
        self.assertNotIn(response.json()['token'], url)

    def test_token_endpoint_checks_csrf(self):
        from django.test import Client
        strict = Client(enforce_csrf_checks=True)
        strict.login(username='alice', password='pass12345')
        self.assertEqual(strict.post(reverse('connect_extension_token')).status_code, 403)
