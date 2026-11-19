from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('myapp', '0033_backfill_item_website'),
    ]

    operations = [
        migrations.AddField(
            model_name='apitoken',
            name='last_used_ip',
            field=models.GenericIPAddressField(blank=True, null=True),
        ),
    ]
