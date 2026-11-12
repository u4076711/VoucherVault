"""Fill Item.website from logo_slug for existing vouchers.

Only empty websites are touched, and invalid slugs are skipped, so no data is
lost. Reversing the migration clears only the websites this migration set.
"""
from django.db import migrations

from myapp.domains import domain_from_logo_slug


def backfill(apps, schema_editor):
    Item = apps.get_model('myapp', 'Item')
    items = Item.objects.filter(website__isnull=True).exclude(logo_slug__isnull=True).exclude(logo_slug='')
    for item in items.iterator():
        domain = domain_from_logo_slug(item.logo_slug)
        if domain:
            Item.objects.filter(pk=item.pk).update(website=domain)


def unfill(apps, schema_editor):
    Item = apps.get_model('myapp', 'Item')
    for item in Item.objects.exclude(website__isnull=True).iterator():
        if item.website == domain_from_logo_slug(item.logo_slug):
            Item.objects.filter(pk=item.pk).update(website=None)


class Migration(migrations.Migration):

    dependencies = [
        ('myapp', '0032_item_website'),
    ]

    operations = [
        migrations.RunPython(backfill, unfill),
    ]
