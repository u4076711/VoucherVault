"""Seed demo vouchers for trying out the browser extension against real shop sites.

    python manage.py seed_demo                 # adds demo data for user "admin"
    python manage.py seed_demo --user alice    # for another existing user
    python manage.py seed_demo --reset         # removes earlier demo data first

Creates vouchers for well-known shops, a few transactions, one expired and one
used voucher (which the extension should hide), and a second user "demo_friend"
who shares a voucher with you (shown with a "Shared with me" badge).
"""
import base64
import datetime
import io
from decimal import Decimal

import qrcode
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from myapp.models import Item, ItemShare, Transaction

DEMO_TAG = '[demo data]'
FRIEND_USERNAME = 'demo_friend'

# name, type, issuer, logo_slug, website, value, currency, days to expiry, value_type, spends
DEMO_ITEMS = [
    ('Amazon gift card', 'giftcard', 'Amazon', 'amazon.co.uk', None, '50.00', 'GBP', 200, 'money', ['-12.49']),
    ('Amazon birthday card', 'giftcard', 'Amazon', 'amazon.com', None, '25.00', 'GBP', 5, 'money', []),
    ('Tesco Clubcard voucher', 'voucher', 'Tesco', 'tesco.com', None, '10.00', 'GBP', 30, 'money', []),
    ('Argos gift card', 'giftcard', 'Argos', 'argos.co.uk', None, '40.00', 'GBP', 120, 'money', ['-15.00']),
    ('John Lewis e-gift', 'giftcard', 'John Lewis', None, 'johnlewis.com', '30.00', 'GBP', 300, 'money', []),
    ('Currys voucher', 'voucher', 'Currys', None, None, '20.00', 'GBP', 60, 'money', []),
    ('IKEA family coupon', 'coupon', 'IKEA', 'ikea.com', None, '15.00', 'GBP', 45, 'percentage', []),
    ('Nike member reward', 'coupon', 'Nike', 'nike.com', None, '10.00', 'GBP', 20, 'percentage', []),
    ('Steam wallet code', 'giftcard', 'Steam', None, 'store.steampowered.com', '20.00', 'GBP', 3650, 'money', []),
    ('Zalando voucher', 'voucher', 'Zalando', 'zalando.co.uk', None, '25.00', 'EUR', 90, 'money', []),
    ('Boots Advantage card', 'loyaltycard', 'Boots', 'boots.com', None, '0', 'GBP', 3650, 'money', []),
    # The extension should NOT show these two:
    ('Expired Amazon card', 'giftcard', 'Amazon', 'amazon.co.uk', None, '15.00', 'GBP', -10, 'money', []),
    ('Used Tesco voucher', 'voucher', 'Tesco', 'tesco.com', None, '5.00', 'GBP', 40, 'money', ['-5.00']),
]

# Owned by demo_friend and shared with the main user.
SHARED_ITEM = ('Sainsbury\'s gift card (shared)', 'giftcard', 'Sainsbury\'s', 'sainsburys.co.uk', None,
               '35.00', 'GBP', 150, 'money', [])


def qr_base64(code):
    buffer = io.BytesIO()
    qrcode.make(code).save(buffer)
    return base64.b64encode(buffer.getvalue()).decode()


class Command(BaseCommand):
    help = 'Create demo vouchers for testing the browser extension.'

    def add_arguments(self, parser):
        parser.add_argument('--user', default='admin', help='Existing username to own the demo data (default: admin)')
        parser.add_argument('--reset', action='store_true', help='Delete earlier demo data before seeding')

    def make_item(self, user, row, index):
        name, item_type, issuer, logo, website, value, currency, days, value_type, spends = row
        code = f'DEMO-{issuer[:3].upper()}-{1000 + index}'
        item = Item.objects.create(
            user=user,
            name=name,
            type=item_type,
            issuer=issuer,
            logo_slug=logo,
            website=website,
            value=Decimal(value),
            value_type=value_type,
            currency=currency,
            redeem_code=code,
            pin=str(4000 + index) if item_type == 'giftcard' else None,
            code_type='qrcode',
            qr_code_base64=qr_base64(code),
            issue_date=timezone.localdate() - datetime.timedelta(days=30),
            expiry_date=timezone.localdate() + datetime.timedelta(days=days),
            description=f'{DEMO_TAG} Created by the seed_demo command.',
        )
        for amount in spends:
            Transaction.objects.create(item=item, description='Demo purchase', value=Decimal(amount))
        if spends and item.value + sum(Decimal(a) for a in spends) <= 0:
            item.is_used = True
            item.save(update_fields=['is_used'])
        return item

    @transaction.atomic
    def handle(self, *args, **options):
        try:
            user = User.objects.get(username=options['user'])
        except User.DoesNotExist:
            raise CommandError(f'User "{options["user"]}" does not exist. Create it first or pass --user.')

        demo_items = Item.objects.filter(description__startswith=DEMO_TAG)
        if options['reset']:
            deleted = demo_items.count()
            demo_items.delete()
            self.stdout.write(f'Removed {deleted} earlier demo item(s).')
        elif demo_items.filter(user=user).exists():
            raise CommandError('Demo data already exists for this user. Run again with --reset to recreate it.')

        for index, row in enumerate(DEMO_ITEMS):
            self.make_item(user, row, index)

        friend, created = User.objects.get_or_create(username=FRIEND_USERNAME)
        if created:
            friend.set_unusable_password()
            friend.save()
        shared = self.make_item(friend, SHARED_ITEM, len(DEMO_ITEMS))
        ItemShare.objects.create(item=shared, shared_with_user=user, shared_by=friend)

        self.stdout.write(self.style.SUCCESS(
            f'Created {len(DEMO_ITEMS)} demo items for "{user.username}" and 1 item shared by "{FRIEND_USERNAME}".'
        ))
        self.stdout.write('Try these sites with the extension: amazon.co.uk (2), tesco.com (1), argos.co.uk (1), '
                          'johnlewis.com (1), currys.co.uk (1), ikea.com (1), nike.com (1), '
                          'store.steampowered.com (1), zalando.co.uk (1), boots.com (1), sainsburys.co.uk (1, shared).')
