from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import ApiToken


@override_settings(CACHES={'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}})
class RateLimitTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user('alice', password='pass12345')
        self.token, raw = ApiToken.create_token(self.user, 'Chrome')
        self.auth = {'HTTP_AUTHORIZATION': f'Bearer {raw}'}

    def test_61st_request_in_a_minute_returns_429(self):
        for _ in range(60):
            self.assertEqual(self.client.get('/api/v1/me', **self.auth).status_code, 200)
        response = self.client.get('/api/v1/me', **self.auth)
        self.assertEqual(response.status_code, 429)
        self.assertTrue(response.has_header('Retry-After'))

    @override_settings(API_RATE_LIMIT_PER_MINUTE=2)
    def test_limit_is_per_token(self):
        _other, other_raw = ApiToken.create_token(self.user, 'Firefox')
        for _ in range(2):
            self.client.get('/api/v1/me', **self.auth)
        self.assertEqual(self.client.get('/api/v1/me', **self.auth).status_code, 429)
        other = self.client.get('/api/v1/me', HTTP_AUTHORIZATION=f'Bearer {other_raw}')
        self.assertEqual(other.status_code, 200)

    @override_settings(API_RATE_LIMIT_PER_MINUTE=1)
    def test_invalid_tokens_get_401_not_429(self):
        self.client.get('/api/v1/me', **self.auth)
        response = self.client.get('/api/v1/me', HTTP_AUTHORIZATION='Bearer vv_wrong')
        self.assertEqual(response.status_code, 401)

    @override_settings(API_RATE_LIMIT_PER_MINUTE=0)
    def test_zero_disables_the_limit(self):
        for _ in range(70):
            self.assertEqual(self.client.get('/api/v1/me', **self.auth).status_code, 200)


class LastUsedIpTests(TestCase):
    def test_ip_is_recorded_and_shown(self):
        user = User.objects.create_user('bob', password='pass12345')
        token, raw = ApiToken.create_token(user, 'Chrome')
        self.client.get('/api/v1/me', HTTP_AUTHORIZATION=f'Bearer {raw}', REMOTE_ADDR='203.0.113.7')
        token.refresh_from_db()
        self.assertEqual(token.last_used_ip, '203.0.113.7')

        self.client.login(username='bob', password='pass12345')
        self.assertContains(self.client.get(reverse('api_tokens')), '203.0.113.7')
