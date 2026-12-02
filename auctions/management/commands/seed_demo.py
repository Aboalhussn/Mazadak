"""Demo data for the presentation (PROJECT_PLAN.md Phase 9).

Creates demo accounts (usernames start with "demo_"), listings with photos in
every state the platform supports, valid bids, notifications, a watchlist entry
and a reported listing. Only demo_ users and their data are ever deleted, so
real accounts and listings are left alone.

    python manage.py seed_demo                 # random password, printed once
    python manage.py seed_demo --password X    # choose the demo password
    python manage.py seed_demo --reset         # remove demo data, then create it again
    python manage.py seed_demo --remove        # remove demo data only
"""

import secrets
from datetime import timedelta
from decimal import Decimal
from io import BytesIO

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from PIL import Image, ImageDraw

from auctions.management.commands.close_auctions import close_auction
from auctions.models import AuctionItem, Bid, Category, ItemImage, Notification, User, Watchlist

PREFIX = 'demo_'

USERS = [
    # username, first name, last name, role, preferred currency
    ('demo_admin', 'Mona', 'Admin', User.Role.ADMIN, 'USD'),
    ('demo_seller1', 'Ahmed', 'Kareem', User.Role.SELLER, 'IQD'),
    ('demo_seller2', 'Sara', 'Hassan', User.Role.SELLER, 'USD'),
    ('demo_buyer1', 'Ali', 'Jaber', User.Role.BUYER, 'USD'),
    ('demo_buyer2', 'Noor', 'Salem', User.Role.BUYER, 'IQD'),
    ('demo_buyer3', 'Omar', 'Faris', User.Role.BUYER, 'USD'),
]

# title, description, category, seller, start price, increment, colours, timing, bids [(buyer, amount)]
# timing: (start offset, end offset) from now, in minutes
LISTINGS = [
    ('Canon AE-1 film camera', 'Classic 35mm film camera with a 50mm f/1.8 lens. Tested and working.\nIncludes strap and original manual.',
     'Electronics', 'demo_seller2', 120, 5, ('#334155', '#64748B'), (-60 * 24, 60 * 26),
     [('demo_buyer1', 125), ('demo_buyer3', 135), ('demo_buyer1', 150)]),
    ('ساعة يد كلاسيكية', 'ساعة يد رجالية كلاسيكية بحالة ممتازة، تعمل بشكل جيد.\nمع العلبة الأصلية.',
     'Watches & jewelry', 'demo_seller1', 300, 10, ('#1E3A8A', '#3B82F6'), (-60 * 5, 60 * 48),
     [('demo_buyer2', 310), ('demo_buyer1', 330)]),
    ('Oak dining table', 'Solid oak table for six people, 180 × 90 cm. Pickup in Baghdad.',
     'Furniture', 'demo_seller2', 250, 10, ('#92400E', '#D97706'), (-60 * 30, 60 * 3),
     [('demo_buyer3', 260), ('demo_buyer2', 280)]),
    ('Vintage Arabic coffee set', 'Brass dallah with six cups. Hand engraved.',
     'Antiques & collectibles', 'demo_seller1', 80, 5, ('#065F46', '#10B981'), (-60 * 2, 12),
     [('demo_buyer1', 85), ('demo_buyer3', 95)]),
    ('كتاب قديم نادر', 'طبعة قديمة نادرة من ديوان شعر، غلاف جلدي أصلي.',
     'Books', 'demo_seller1', 40, 2, ('#7C2D12', '#EA580C'), (60, 60 * 72),
     []),
    ('Leather messenger bag', 'Handmade brown leather bag, fits a 15-inch laptop.',
     'Fashion', 'demo_seller2', 60, 5, ('#78350F', '#B45309'), (-60 * 24 * 4, -60 * 2),
     [('demo_buyer2', 65), ('demo_buyer1', 75), ('demo_buyer2', 90)]),
    ('Mountain bike', '27.5-inch wheels, 21 gears, recently serviced.',
     'Vehicles', 'demo_seller1', 150, 10, ('#4C1D95', '#8B5CF6'), (-60 * 24 * 3, -60 * 5),
     []),
    ('Wireless headphones', 'Noise-cancelling over-ear headphones, 30-hour battery.',
     'Electronics', 'demo_seller2', 70, 5, ('#0F172A', '#475569'), (-60 * 10, 60 * 24 * 2),
     []),
]

REPORTED_TITLE = 'Wireless headphones'
WATCHED = [('demo_buyer1', 'Oak dining table'), ('demo_buyer2', 'Canon AE-1 film camera')]


def placeholder_photo(colours, variant):
    """A clean two-tone placeholder image (the demo has no real product photos)."""
    width, height = 800, 600
    image = Image.new('RGB', (width, height), colours[0])
    draw = ImageDraw.Draw(image)
    if variant == 0:
        draw.ellipse((250, 150, 550, 450), fill=colours[1])
    else:
        draw.rounded_rectangle((220, 170, 580, 430), radius=40, fill=colours[1])
    buffer = BytesIO()
    image.save(buffer, 'JPEG', quality=85)
    return ContentFile(buffer.getvalue())


class Command(BaseCommand):
    help = 'Create demo accounts, listings, bids and notifications for the presentation.'

    def add_arguments(self, parser):
        parser.add_argument('--password', help='Password for every demo account (default: a random one, printed once).')
        parser.add_argument('--reset', action='store_true', help='Remove existing demo data first.')
        parser.add_argument('--remove', action='store_true', help='Only remove demo data.')

    def handle(self, *args, **options):
        if options['remove']:
            self.stdout.write(self.style.SUCCESS(f'Removed demo data: {remove_demo_data()}'))
            return
        if User.objects.filter(username__startswith=PREFIX).exists():
            if not options['reset']:
                raise CommandError('Demo data already exists. Use --reset to recreate it or --remove to delete it.')
            remove_demo_data()

        password = options['password'] or secrets.token_urlsafe(9)
        summary = create_demo_data(password)

        self.stdout.write(self.style.SUCCESS('Demo data created:'))
        for line in summary:
            self.stdout.write(f'  {line}')
        self.stdout.write('')
        self.stdout.write('Demo accounts (all share one password):')
        for username, first, last, role, currency in USERS:
            self.stdout.write(f'  {username:<14} {role:<7} {first} {last}, prices in {currency}')
        if not options['password']:
            self.stdout.write(self.style.WARNING(f'  Password: {password}   (shown only now; use --password to choose one)'))


def remove_demo_data():
    users = User.objects.filter(username__startswith=PREFIX)
    items = AuctionItem.objects.filter(seller__in=users)
    with transaction.atomic():
        for image in ItemImage.objects.filter(item__in=items):
            image.image.delete(save=False)
        # Bids and winners point at users and items with PROTECT, so clear them first.
        Bid.objects.filter(Q(item__in=items) | Q(bidder__in=users)).delete()
        AuctionItem.objects.filter(winner__in=users).update(winner=None, final_price=None)
        item_count = items.count()
        items.delete()
        user_count = users.count()
        users.delete()
    return f'{user_count} users, {item_count} listings'


@transaction.atomic
def create_demo_data(password):
    users = {}
    for username, first, last, role, currency in USERS:
        user = User(username=username, email=f'{username}@example.com', first_name=first, last_name=last,
                    role=role, preferred_currency=currency)
        user.set_password(password)
        user.save()
        users[username] = user

    now = timezone.now()
    items = {}
    bid_count = 0
    for title, description, category, seller, price, step, colours, (start, end), bids in LISTINGS:
        item = AuctionItem.objects.create(
            seller=users[seller], category=Category.objects.get(name=category), title=title, description=description,
            starting_price=Decimal(price), min_increment=Decimal(step),
            start_time=now + timedelta(minutes=start), end_time=now + timedelta(minutes=end),
            status=AuctionItem.Status.ACTIVE if start <= 0 else AuctionItem.Status.SCHEDULED,
        )
        for variant in range(2):
            photo = placeholder_photo(colours, variant)
            ItemImage.objects.create(item=item, image=ContentFile(photo.read(), name=f'demo-{item.pk}-{variant}.jpg'))

        # Bids follow the platform's rule (each ≥ previous + increment), spread over the auction so far,
        # with the same notifications a real bid would create.
        previous = None
        current = item.starting_price
        bid_start = item.start_time
        bid_end = min(item.end_time, now)
        for index, (buyer, amount) in enumerate(bids):
            amount = Decimal(amount)
            assert amount >= current + item.min_increment, f'demo bid on {title} breaks the increment rule'
            bid = Bid.objects.create(item=item, bidder=users[buyer], amount=amount)
            moment = bid_start + (bid_end - bid_start) * (index + 1) / (len(bids) + 1)
            Bid.objects.filter(pk=bid.pk).update(timestamp=moment)
            Notification.objects.create(user=item.seller, item=item, kind=Notification.Kind.NEW_BID)
            if previous and previous != buyer:
                Notification.objects.create(user=users[previous], item=item, kind=Notification.Kind.OUTBID)
            previous, current = buyer, amount
            bid_count += 1
        items[title] = item

    closed = [close_auction(item.pk) for item in items.values() if item.end_time <= now]

    for username, title in WATCHED:
        Watchlist.objects.create(user=users[username], item=items[title])
    Notification.objects.create(
        user=users['demo_admin'], item=items[REPORTED_TITLE], kind=Notification.Kind.REPORT,
        message='The description says new, but the photos look used.',
    )

    return [
        f'{len(users)} accounts',
        f'{len(items)} listings with 2 photos each: '
        f'{sum(1 for i in items.values() if i.status == "active" and i.end_time > now)} live, '
        f'{sum(1 for i in items.values() if i.status == "scheduled")} upcoming, '
        f'{closed.count(AuctionItem.Status.CLOSED)} closed with a winner, '
        f'{closed.count(AuctionItem.Status.NO_WINNER)} closed with no winner',
        f'{bid_count} bids, watchlist entries, notifications and 1 reported listing',
        '"Vintage Arabic coffee set" ends about 12 minutes after seeding, to demonstrate closing live',
    ]
