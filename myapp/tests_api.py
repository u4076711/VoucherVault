import datetime
import json
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone

from .models import ApiToken, Item, ItemShare, Transaction


def make_item(user, **kwargs):
    defaults = {
        'type': 'giftcard',
        'name': 'Amazon gift card',
        'redeem_code': 'AMZ-1234',
        'issuer': 'Amazon',
        'logo_slug': 'amazon.co.uk',
        'expiry_date': timezone.localdate() + datetime.timedelta(days=60),
        'value': Decimal('50.00'),
        'currency': 'GBP',
    }
    defaults.update(kwargs)
    return Item.objects.create(user=user, **defaults)


class ApiTestCase(TestCase):
    def setUp(self):
        self.alice = User.objects.create_user('alice', password='pass12345')
        self.bob = User.objects.create_user('bob', password='pass12345')
        self.token, self.raw = ApiToken.create_token(self.alice, 'Chrome')
        self.auth = {'HTTP_AUTHORIZATION': f'Bearer {self.raw}'}

    def get(self, url, **extra):
        return self.client.get(url, **{**self.auth, **extra})

    def post_json(self, url, data, **extra):
        return self.client.post(url, json.dumps(data), content_type='application/json', **{**self.auth, **extra})


class AuthTests(ApiTestCase):
    def test_missing_token_returns_401(self):
        response = self.client.get('/api/v1/me')
        self.assertEqual(response.status_code, 401)
        self.assertIn('Bearer', response['WWW-Authenticate'])

    def test_wrong_token_returns_401(self):
        response = self.client.get('/api/v1/me', HTTP_AUTHORIZATION='Bearer vv_nope')
        self.assertEqual(response.status_code, 401)

    def test_wrong_scheme_returns_401(self):
        response = self.client.get('/api/v1/me', HTTP_AUTHORIZATION=f'Token {self.raw}')
        self.assertEqual(response.status_code, 401)

    def test_revoked_token_returns_401(self):
        self.token.revoke()
        self.assertEqual(self.get('/api/v1/me').status_code, 401)

    def test_expired_token_returns_401(self):
        self.token.expires_at = timezone.now() - datetime.timedelta(minutes=1)
        self.token.save()
        self.assertEqual(self.get('/api/v1/me').status_code, 401)

    def test_me_returns_user_and_updates_last_used(self):
        response = self.get('/api/v1/me')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['username'], 'alice')
        self.token.refresh_from_db()
        self.assertIsNotNone(self.token.last_used_at)

    def test_session_login_is_not_enough(self):
        self.client.login(username='alice', password='pass12345')
        self.assertEqual(self.client.get('/api/v1/me').status_code, 401)

    def test_api_url_is_not_language_prefixed(self):
        response = self.get('/api/v1/me')
        self.assertNotIn(response.status_code, (301, 302))


class ShopsAndItemsTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.amazon = make_item(self.alice)
        make_item(self.alice, name='Second Amazon card', redeem_code='AMZ-2')
        self.tesco = make_item(self.alice, name='Tesco voucher', issuer='Tesco', logo_slug='tesco.com')
        make_item(self.alice, name='Old card', expiry_date=timezone.localdate() - datetime.timedelta(days=1))
        make_item(self.alice, name='Used card', is_used=True)
        self.bob_item = make_item(self.bob, name='Bob Argos', issuer='Argos', logo_slug='argos.co.uk')

    def test_shops_counts_active_items_without_codes(self):
        response = self.get('/api/v1/shops')
        self.assertEqual(response.status_code, 200)
        shops = {s['issuer']: s for s in response.json()['shops']}
        self.assertEqual(shops['Amazon']['count'], 2)
        self.assertEqual(shops['Tesco']['count'], 1)
        self.assertNotIn('Argos', shops)
        self.assertNotIn('AMZ-1234', response.content.decode())

    def test_items_filtered_by_issuer(self):
        response = self.get('/api/v1/items?shop=amazon')
        names = [i['name'] for i in response.json()['items']]
        self.assertEqual(sorted(names), ['Amazon gift card', 'Second Amazon card'])

    def test_items_filtered_by_logo_domain(self):
        response = self.get('/api/v1/items?shop=tesco.com')
        self.assertEqual([i['name'] for i in response.json()['items']], ['Tesco voucher'])

    def test_item_list_does_not_include_codes(self):
        response = self.get('/api/v1/items')
        self.assertNotIn('redeem_code', response.json()['items'][0])

    def test_item_detail_includes_code_and_balance(self):
        Transaction.objects.create(item=self.amazon, description='Shop', value=Decimal('-10.00'))
        response = self.get(f'/api/v1/items/{self.amazon.id}')
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['redeem_code'], 'AMZ-1234')
        self.assertEqual(Decimal(data['balance']), Decimal('40.00'))

    def test_other_users_item_returns_404(self):
        self.assertEqual(self.get(f'/api/v1/items/{self.bob_item.id}').status_code, 404)

    def test_shared_item_is_visible(self):
        ItemShare.objects.create(item=self.bob_item, shared_with_user=self.alice, shared_by=self.bob)
        response = self.get(f'/api/v1/items/{self.bob_item.id}')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['shared_with_me'])
        shops = {s['issuer'] for s in self.get('/api/v1/shops').json()['shops']}
        self.assertIn('Argos', shops)

    def test_balance_not_multiplied_by_shares(self):
        carol = User.objects.create_user('carol', password='pass12345')
        ItemShare.objects.create(item=self.amazon, shared_with_user=self.bob, shared_by=self.alice)
        ItemShare.objects.create(item=self.amazon, shared_with_user=carol, shared_by=self.alice)
        Transaction.objects.create(item=self.amazon, description='Shop', value=Decimal('-10.00'))
        data = self.get(f'/api/v1/items/{self.amazon.id}').json()
        self.assertEqual(Decimal(data['balance']), Decimal('40.00'))


class SpendTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.item = make_item(self.alice)
        self.url = f'/api/v1/items/{self.item.id}/spend'

    def test_spend_creates_negative_transaction(self):
        response = self.post_json(self.url, {'amount': '12.50'})
        self.assertEqual(response.status_code, 201)
        self.assertEqual(Decimal(response.json()['balance']), Decimal('37.50'))
        self.assertEqual(self.item.transactions.get().value, Decimal('-12.50'))

    def test_spend_more_than_balance_returns_409(self):
        Transaction.objects.create(item=self.item, description='Shop', value=Decimal('-45.00'))
        response = self.post_json(self.url, {'amount': '10'})
        self.assertEqual(response.status_code, 409)
        self.assertEqual(Decimal(response.json()['balance']), Decimal('5.00'))
        self.assertEqual(self.item.transactions.count(), 1)

    def test_spending_full_balance_marks_item_used(self):
        response = self.post_json(self.url, {'amount': '50'})
        self.assertEqual(response.status_code, 201)
        self.item.refresh_from_db()
        self.assertTrue(self.item.is_used)

    def test_invalid_amounts_return_400(self):
        for amount in ['0', '-5', 'abc', '1.234', None, 'NaN']:
            response = self.post_json(self.url, {'amount': amount})
            self.assertEqual(response.status_code, 400, amount)
        self.assertEqual(self.item.transactions.count(), 0)

    def test_invalid_json_returns_400(self):
        response = self.client.post(self.url, 'not json', content_type='application/json', **self.auth)
        self.assertEqual(response.status_code, 400)

    def test_shared_user_cannot_spend(self):
        bob_token, bob_raw = ApiToken.create_token(self.bob, 'Bob')
        ItemShare.objects.create(item=self.item, shared_with_user=self.bob, shared_by=self.alice)
        response = self.client.post(self.url, json.dumps({'amount': '5'}), content_type='application/json',
                                    HTTP_AUTHORIZATION=f'Bearer {bob_raw}')
        self.assertEqual(response.status_code, 403)

    def test_stranger_gets_404(self):
        _t, bob_raw = ApiToken.create_token(self.bob, 'Bob')
        response = self.client.post(self.url, json.dumps({'amount': '5'}), content_type='application/json',
                                    HTTP_AUTHORIZATION=f'Bearer {bob_raw}')
        self.assertEqual(response.status_code, 404)

    def test_percentage_voucher_cannot_be_spent(self):
        item = make_item(self.alice, value_type='percentage', value=Decimal('10'))
        response = self.post_json(f'/api/v1/items/{item.id}/spend', {'amount': '1'})
        self.assertEqual(response.status_code, 400)

    def test_spend_requires_post(self):
        self.assertEqual(self.get(self.url).status_code, 405)


class CorsTests(ApiTestCase):
    def test_extension_origin_gets_cors_headers(self):
        origin = 'chrome-extension://abcdefghijklmnop'
        response = self.get('/api/v1/me', HTTP_ORIGIN=origin)
        self.assertEqual(response['Access-Control-Allow-Origin'], origin)

    def test_firefox_extension_origin_allowed(self):
        origin = 'moz-extension://1234-5678'
        response = self.get('/api/v1/me', HTTP_ORIGIN=origin)
        self.assertEqual(response['Access-Control-Allow-Origin'], origin)

    def test_preflight_returns_204(self):
        response = self.client.options('/api/v1/items', HTTP_ORIGIN='chrome-extension://abc',
                                       HTTP_ACCESS_CONTROL_REQUEST_METHOD='GET')
        self.assertEqual(response.status_code, 204)
        self.assertIn('Authorization', response['Access-Control-Allow-Headers'])

    def test_website_origin_gets_no_cors_headers(self):
        response = self.get('/api/v1/me', HTTP_ORIGIN='https://evil.example')
        self.assertFalse(response.has_header('Access-Control-Allow-Origin'))


class LegacyStatsApiTests(TestCase):
    def test_stats_endpoint_still_requires_old_token(self):
        response = self.client.get('/api/get/stats', follow=True)
        self.assertIn(response.status_code, (401, 403))
