import datetime
from decimal import Decimal
from importlib import import_module

from django.apps import apps as django_apps
from django.contrib.auth.models import User
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from .domains import domain_from_logo_slug, normalize_domain
from .forms import ItemForm
from .models import ApiToken, Item


class NormalizeDomainTests(SimpleTestCase):
    def test_plain_domain(self):
        self.assertEqual(normalize_domain('amazon.co.uk'), 'amazon.co.uk')

    def test_strips_scheme_www_path_port_and_case(self):
        self.assertEqual(normalize_domain('https://www.Amazon.co.uk:443/gift?x=1'), 'amazon.co.uk')

    def test_keeps_other_subdomains(self):
        self.assertEqual(normalize_domain('shop.tesco.com'), 'shop.tesco.com')

    def test_empty_is_none(self):
        self.assertIsNone(normalize_domain(''))
        self.assertIsNone(normalize_domain('   '))
        self.assertIsNone(normalize_domain(None))

    def test_invalid_values_raise(self):
        for value in ['not a domain', 'amazon', 'http://', 'amazon..com', '-amazon.com', 'amazon.c0m']:
            with self.assertRaises(ValueError, msg=value):
                normalize_domain(value)

    def test_logo_slug_helper_never_raises(self):
        self.assertEqual(domain_from_logo_slug('amazon.com'), 'amazon.com')
        self.assertIsNone(domain_from_logo_slug('amazon'))
        self.assertIsNone(domain_from_logo_slug(None))


def form_data(**overrides):
    data = {
        'name': 'Gift card', 'issuer': 'Amazon', 'redeem_code': 'ABC123', 'type': 'giftcard',
        'value': '25', 'value_type': 'money', 'currency': 'GBP', 'code_type': 'qrcode',
        'issue_date': timezone.localdate().isoformat(),
        'expiry_date': (timezone.localdate() + datetime.timedelta(days=30)).isoformat(),
        'logo_slug': 'amazon.co.uk', 'website': '',
    }
    data.update(overrides)
    return data


class ItemFormWebsiteTests(TestCase):
    def test_website_is_normalised(self):
        form = ItemForm(data=form_data(website='https://www.Amazon.co.uk/gift'))
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data['website'], 'amazon.co.uk')

    def test_invalid_website_is_rejected(self):
        form = ItemForm(data=form_data(website='not a domain'))
        self.assertFalse(form.is_valid())
        self.assertIn('website', form.errors)

    def test_website_is_optional(self):
        form = ItemForm(data=form_data(website=''))
        self.assertTrue(form.is_valid(), form.errors)
        self.assertIsNone(form.cleaned_data['website'])


class ItemWebsiteAutoFillTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('alice', password='pass12345')

    def make(self, **kwargs):
        defaults = dict(user=self.user, type='giftcard', name='Card', redeem_code='X', issuer='Amazon',
                        expiry_date=timezone.localdate() + datetime.timedelta(days=30), value=Decimal('10'))
        defaults.update(kwargs)
        return Item.objects.create(**defaults)

    def test_autofilled_from_logo_slug(self):
        self.assertEqual(self.make(logo_slug='amazon.co.uk').website, 'amazon.co.uk')

    def test_explicit_website_is_kept(self):
        self.assertEqual(self.make(logo_slug='amazon.com', website='amazon.de').website, 'amazon.de')

    def test_invalid_slug_leaves_website_empty(self):
        self.assertIsNone(self.make(logo_slug='amazon').website)

    def test_shops_api_includes_website(self):
        self.make(logo_slug='amazon.co.uk')
        _token, raw = ApiToken.create_token(self.user, 'Chrome')
        response = self.client.get('/api/v1/shops', HTTP_AUTHORIZATION=f'Bearer {raw}')
        self.assertEqual(response.json()['shops'][0]['website'], 'amazon.co.uk')

    def test_items_api_matches_on_website(self):
        self.make(logo_slug=None, website='argos.co.uk', issuer='Argos Ltd')
        _token, raw = ApiToken.create_token(self.user, 'Chrome')
        response = self.client.get('/api/v1/items?shop=argos', HTTP_AUTHORIZATION=f'Bearer {raw}')
        self.assertEqual(len(response.json()['items']), 1)


class BackfillMigrationTests(TestCase):
    def test_backfill_fills_only_empty_websites(self):
        user = User.objects.create_user('bob', password='pass12345')
        base = dict(user=user, type='giftcard', name='Card', redeem_code='X', issuer='Shop',
                    expiry_date=timezone.localdate(), value=Decimal('5'))
        a = Item.objects.create(logo_slug='tesco.com', **base)
        b = Item.objects.create(logo_slug='amazon.com', website='amazon.de', **base)
        c = Item.objects.create(logo_slug='nonsense', **base)
        # Simulate data that existed before the website field was introduced.
        Item.objects.filter(pk__in=[a.pk, c.pk]).update(website=None)

        migration = import_module('myapp.migrations.0033_backfill_item_website')
        migration.backfill(django_apps, None)

        a.refresh_from_db(); b.refresh_from_db(); c.refresh_from_db()
        self.assertEqual(a.website, 'tesco.com')
        self.assertEqual(b.website, 'amazon.de')
        self.assertIsNone(c.website)
