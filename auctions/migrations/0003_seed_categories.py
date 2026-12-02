from django.db import migrations

CATEGORIES = [
    ('Electronics', 'إلكترونيات', 'Phones, computers, cameras and other devices.'),
    ('Vehicles', 'مركبات', 'Cars, motorcycles and parts.'),
    ('Furniture', 'أثاث', 'Home and office furniture.'),
    ('Fashion', 'أزياء', 'Clothing, shoes and bags.'),
    ('Watches & jewelry', 'ساعات ومجوهرات', 'Watches, rings, necklaces and more.'),
    ('Antiques & collectibles', 'تحف ومقتنيات', 'Antiques, coins, art and collectibles.'),
    ('Books', 'كتب', 'Books and magazines.'),
    ('Other', 'أخرى', 'Anything else.'),
]


def create_categories(apps, schema_editor):
    Category = apps.get_model('auctions', 'Category')
    for name, name_ar, description in CATEGORIES:
        Category.objects.get_or_create(name=name, defaults={'name_ar': name_ar, 'description': description})


def delete_categories(apps, schema_editor):
    names = [name for name, _, _ in CATEGORIES]
    apps.get_model('auctions', 'Category').objects.filter(name__in=names, items__isnull=True).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('auctions', '0002_seed_exchange_rate'),
    ]

    operations = [
        migrations.RunPython(create_categories, delete_categories),
    ]
