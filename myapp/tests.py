import datetime

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import ApiToken


class ApiTokenModelTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('alice', password='pass12345')

    def test_raw_token_is_not_stored(self):
        token, raw = ApiToken.create_token(self.user, 'Laptop')
        self.assertTrue(raw.startswith(ApiToken.TOKEN_PREFIX))
        self.assertNotEqual(token.token_hash, raw)
        self.assertEqual(token.token_hash, ApiToken.hash_token(raw))
        self.assertEqual(len(token.token_hash), 64)

    def test_tokens_are_unique(self):
        _t1, raw1 = ApiToken.create_token(self.user, 'One')
        _t2, raw2 = ApiToken.create_token(self.user, 'Two')
        self.assertNotEqual(raw1, raw2)

    def test_authenticate_valid_token(self):
        token, raw = ApiToken.create_token(self.user, 'Laptop')
        self.assertEqual(ApiToken.authenticate(raw), token)

    def test_authenticate_rejects_wrong_or_empty_token(self):
        ApiToken.create_token(self.user, 'Laptop')
        self.assertIsNone(ApiToken.authenticate('vv_wrong'))
        self.assertIsNone(ApiToken.authenticate(''))
        self.assertIsNone(ApiToken.authenticate(None))

    def test_expiry(self):
        token, raw = ApiToken.create_token(self.user, 'Short', expires_in_days=30)
        self.assertFalse(token.is_expired)
        token.expires_at = timezone.now() - datetime.timedelta(seconds=1)
        token.save()
        self.assertTrue(token.is_expired)
        self.assertIsNone(ApiToken.authenticate(raw))

    def test_never_expires(self):
        token, _raw = ApiToken.create_token(self.user, 'Forever')
        self.assertIsNone(token.expires_at)
        self.assertTrue(token.is_active)

    def test_revoked_token_is_rejected(self):
        token, raw = ApiToken.create_token(self.user, 'Laptop')
        token.revoke()
        self.assertTrue(token.is_revoked)
        self.assertIsNone(ApiToken.authenticate(raw))

    def test_inactive_user_is_rejected(self):
        _token, raw = ApiToken.create_token(self.user, 'Laptop')
        self.user.is_active = False
        self.user.save()
        self.assertIsNone(ApiToken.authenticate(raw))


class ApiTokenViewTests(TestCase):
    def setUp(self):
        self.alice = User.objects.create_user('alice', password='pass12345')
        self.bob = User.objects.create_user('bob', password='pass12345')
        self.client.login(username='alice', password='pass12345')

    def test_page_requires_login(self):
        self.client.logout()
        response = self.client.get(reverse('api_tokens'))
        self.assertEqual(response.status_code, 302)

    def test_create_token_shows_it_once(self):
        response = self.client.post(reverse('api_tokens'), {'name': 'Chrome', 'expires_in_days': '90'})
        self.assertEqual(response.status_code, 200)
        raw = response.context['new_token']
        self.assertTrue(raw.startswith('vv_'))
        self.assertContains(response, raw)
        token = ApiToken.objects.get(user=self.alice)
        self.assertIsNotNone(token.expires_at)

        # A fresh page load does not reveal the token again.
        response = self.client.get(reverse('api_tokens'))
        self.assertNotContains(response, raw)

    def test_user_only_sees_own_tokens(self):
        ApiToken.create_token(self.alice, 'Alice token')
        ApiToken.create_token(self.bob, 'Bob token')
        response = self.client.get(reverse('api_tokens'))
        self.assertContains(response, 'Alice token')
        self.assertNotContains(response, 'Bob token')

    def test_revoke_own_token(self):
        token, _raw = ApiToken.create_token(self.alice, 'Laptop')
        response = self.client.post(reverse('revoke_api_token', args=[token.id]))
        self.assertRedirects(response, reverse('api_tokens'))
        token.refresh_from_db()
        self.assertTrue(token.is_revoked)

    def test_cannot_revoke_other_users_token(self):
        token, _raw = ApiToken.create_token(self.bob, 'Bob token')
        response = self.client.post(reverse('revoke_api_token', args=[token.id]))
        self.assertEqual(response.status_code, 404)
        token.refresh_from_db()
        self.assertFalse(token.is_revoked)

    def test_revoke_requires_post(self):
        token, _raw = ApiToken.create_token(self.alice, 'Laptop')
        response = self.client.get(reverse('revoke_api_token', args=[token.id]))
        self.assertEqual(response.status_code, 405)
