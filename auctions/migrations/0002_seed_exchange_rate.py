from decimal import Decimal

from django.db import migrations

# Starting value only; an administrator sets the real rate from the dashboard or Django admin.
INITIAL_IQD_PER_USD = Decimal('1310.0000')


def create_iqd_rate(apps, schema_editor):
    ExchangeRate = apps.get_model('auctions', 'ExchangeRate')
    ExchangeRate.objects.get_or_create(currency='IQD', defaults={'rate': INITIAL_IQD_PER_USD})


def delete_iqd_rate(apps, schema_editor):
    apps.get_model('auctions', 'ExchangeRate').objects.filter(currency='IQD').delete()


class Migration(migrations.Migration):

    dependencies = [
        ('auctions', '0001_initial'),
    ]

    operations = [
        migrations.RunPython(create_iqd_rate, delete_iqd_rate),
    ]
