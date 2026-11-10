from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('myapp', '0031_apitoken'),
    ]

    operations = [
        migrations.AddField(
            model_name='item',
            name='website',
            field=models.CharField(blank=True, default=None, help_text='Shop domain used by the browser extension, e.g. amazon.co.uk', max_length=253, null=True),
        ),
    ]
