from io import StringIO

from django.contrib.auth.models import User
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from .models import Item, ItemShare


class SeedDemoTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('admin', password='pass12345')

    def test_seed_creates_items_and_share(self):
        call_command('seed_demo', stdout=StringIO())
        self.assertEqual(Item.objects.filter(user=self.user).count(), 13)
        self.assertTrue(ItemShare.objects.filter(shared_with_user=self.user).exists())
        self.assertTrue(Item.objects.get(name='Used Tesco voucher').is_used)
        self.assertEqual(Item.objects.get(name='Amazon gift card').website, 'amazon.co.uk')

    def test_second_run_needs_reset(self):
        call_command('seed_demo', stdout=StringIO())
        with self.assertRaises(CommandError):
            call_command('seed_demo', stdout=StringIO())
        call_command('seed_demo', '--reset', stdout=StringIO())
        self.assertEqual(Item.objects.filter(user=self.user).count(), 13)

    def test_unknown_user(self):
        with self.assertRaises(CommandError):
            call_command('seed_demo', '--user', 'nobody', stdout=StringIO())
