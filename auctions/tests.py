import re
from datetime import datetime, timedelta
from decimal import Decimal

from django.contrib.auth.models import AnonymousUser
from django.core import mail
from django.core.exceptions import PermissionDenied
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.http import HttpResponse
from django.test import Client, RequestFactory, TestCase
from django.urls import reverse
from django.utils import timezone

from .models import AuctionItem, Category, ExchangeRate, User, Watchlist
from .views import admin_required, bidder_required, seller_required

PASSWORD = 'Str0ng-Test-Pass!'


def make_user(username, role=User.Role.BUYER, **extra):
    return User.objects.create_user(
        username=username, email=f'{username}@example.com', password=PASSWORD, role=role, **extra
    )


class RegistrationTests(TestCase):
    def register(self, **overrides):
        data = {
            'username': 'newbuyer',
            'email': 'newbuyer@example.com',
            'role': 'buyer',
            'phone': '0770 123 4567',
            'password1': PASSWORD,
            'password2': PASSWORD,
        }
        data.update(overrides)
        return self.client.post(reverse('register'), data)

    def test_register_as_buyer_logs_in(self):
        response = self.register()
        # Registration lands on '/', which sends buyers to the auctions list.
        self.assertRedirects(response, reverse('landing'), target_status_code=302)
        self.assertRedirects(self.client.get(reverse('landing')), reverse('home'))
        user = User.objects.get(username='newbuyer')
        self.assertEqual(user.role, User.Role.BUYER)
        self.assertEqual(int(self.client.session['_auth_user_id']), user.pk)

    def test_register_as_seller(self):
        self.register(username='newseller', email='newseller@example.com', role='seller')
        self.assertEqual(User.objects.get(username='newseller').role, User.Role.SELLER)

    def test_cannot_register_as_admin(self):
        response = self.register(role='admin')
        self.assertEqual(response.status_code, 200)
        self.assertIn('role', response.context['form'].errors)
        self.assertFalse(User.objects.filter(username='newbuyer').exists())

    def test_duplicate_email_rejected_case_insensitive(self):
        make_user('existing')
        response = self.register(email='EXISTING@example.com')
        self.assertIn('email', response.context['form'].errors)

    def test_password_is_hashed(self):
        self.register()
        user = User.objects.get(username='newbuyer')
        self.assertNotEqual(user.password, PASSWORD)
        self.assertTrue(user.check_password(PASSWORD))

    def test_register_without_csrf_token_rejected(self):
        client = Client(enforce_csrf_checks=True)
        response = client.post(reverse('register'), {'username': 'x'})
        self.assertEqual(response.status_code, 403)


class LoginLogoutTests(TestCase):
    def setUp(self):
        self.user = make_user('alice')

    def test_login_and_logout(self):
        response = self.client.post(reverse('login'), {'username': 'alice', 'password': PASSWORD})
        self.assertRedirects(response, reverse('landing'), target_status_code=302)
        self.assertIn('_auth_user_id', self.client.session)

        self.assertEqual(self.client.get(reverse('logout')).status_code, 405)  # logout is POST only
        response = self.client.post(reverse('logout'), follow=True)
        # Logout lands on the login page with a toast.
        self.assertRedirects(response, reverse('login'))
        self.assertContains(response, 'You have been logged out successfully.')
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_wrong_password_rejected(self):
        response = self.client.post(reverse('login'), {'username': 'alice', 'password': 'wrong'})
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_deactivated_user_cannot_log_in(self):
        self.user.is_active = False
        self.user.save()
        self.client.post(reverse('login'), {'username': 'alice', 'password': PASSWORD})
        self.assertNotIn('_auth_user_id', self.client.session)


class PasswordResetTests(TestCase):
    def test_full_reset_flow(self):
        make_user('bob')
        response = self.client.post(reverse('password_reset'), {'email': 'bob@example.com'})
        self.assertRedirects(response, reverse('password_reset_done'))
        self.assertEqual(len(mail.outbox), 1)

        link = re.search(r'http://testserver(/accounts/reset/\S+/\S+/)', mail.outbox[0].body).group(1)
        response = self.client.get(link, follow=True)
        self.assertTrue(response.context['validlink'])
        set_password_url = response.redirect_chain[-1][0]

        new_password = 'An0ther-Str0ng-Pass!'
        response = self.client.post(
            set_password_url, {'new_password1': new_password, 'new_password2': new_password}
        )
        self.assertRedirects(response, reverse('password_reset_complete'))
        self.assertTrue(User.objects.get(username='bob').check_password(new_password))

    def test_unknown_email_sends_nothing(self):
        self.client.post(reverse('password_reset'), {'email': 'nobody@example.com'})
        self.assertEqual(len(mail.outbox), 0)


class ProfileTests(TestCase):
    def setUp(self):
        self.user = make_user('carol')

    def test_profile_requires_login(self):
        response = self.client.get(reverse('profile'))
        self.assertRedirects(response, f"{reverse('login')}?next={reverse('profile')}")

    def test_edit_profile(self):
        self.client.force_login(self.user)
        response = self.client.post(
            reverse('profile'),
            {'first_name': 'Carol', 'last_name': 'Ali', 'email': 'carol.new@example.com', 'phone': '07701112233',
             'preferred_currency': 'IQD'},
        )
        self.assertRedirects(response, reverse('profile'))
        self.user.refresh_from_db()
        self.assertEqual(
            (self.user.first_name, self.user.last_name, self.user.email, self.user.preferred_currency),
            ('Carol', 'Ali', 'carol.new@example.com', 'IQD'),
        )

    def test_cannot_take_another_users_email(self):
        make_user('dave')
        self.client.force_login(self.user)
        response = self.client.post(
            reverse('profile'),
            {'first_name': '', 'last_name': '', 'email': 'dave@example.com', 'phone': '07701112233',
             'preferred_currency': 'USD'},
        )
        self.assertIn('email', response.context['form'].errors)


class RoleCheckTests(TestCase):
    """The role decorators protect every role-restricted view in later phases."""

    def setUp(self):
        self.factory = RequestFactory()
        self.buyer = make_user('buyer1')
        self.seller = make_user('seller1', role=User.Role.SELLER)
        self.admin = make_user('admin1', role=User.Role.ADMIN)

    def call(self, decorator, user):
        view = decorator(lambda request: HttpResponse('ok'))
        request = self.factory.get('/protected/')
        request.user = user
        return view(request)

    def assertAllowed(self, decorator, user):
        self.assertEqual(self.call(decorator, user).status_code, 200)

    def assertForbidden(self, decorator, user):
        with self.assertRaises(PermissionDenied):
            self.call(decorator, user)

    def test_guest_redirected_to_login(self):
        for decorator in (seller_required, admin_required, bidder_required):
            response = self.call(decorator, AnonymousUser())
            self.assertEqual(response.status_code, 302)
            self.assertTrue(response.url.startswith(reverse('login')))

    def test_seller_required(self):
        self.assertAllowed(seller_required, self.seller)
        self.assertForbidden(seller_required, self.buyer)
        self.assertForbidden(seller_required, self.admin)

    def test_admin_required(self):
        self.assertAllowed(admin_required, self.admin)
        self.assertForbidden(admin_required, self.buyer)
        self.assertForbidden(admin_required, self.seller)

    def test_bidder_required_allows_buyers_and_sellers_only(self):
        self.assertAllowed(bidder_required, self.buyer)
        self.assertAllowed(bidder_required, self.seller)
        self.assertForbidden(bidder_required, self.admin)

    def test_django_admin_refuses_non_admins(self):
        self.client.force_login(self.seller)
        response = self.client.get(reverse('admin:index'))
        self.assertEqual(response.status_code, 302)  # sent to the admin login page
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse('admin:index')).status_code, 200)


class UserRoleTests(TestCase):
    def test_admin_role_gets_django_admin_access(self):
        admin = make_user('boss', role=User.Role.ADMIN)
        self.assertTrue(admin.is_staff and admin.is_superuser)

    def test_other_roles_have_no_staff_access(self):
        user = make_user('plain', is_staff=True, is_superuser=True)
        self.assertFalse(user.is_staff or user.is_superuser)

    def test_createsuperuser_gets_admin_role(self):
        call_command('createsuperuser', username='root', email='root@example.com', interactive=False, verbosity=0)
        self.assertEqual(User.objects.get(username='root').role, User.Role.ADMIN)


class ModelConstraintTests(TestCase):
    def setUp(self):
        self.seller = make_user('seller2', role=User.Role.SELLER)
        self.category = Category.objects.get(name='Electronics')  # seeded by migration 0003
        self.start = timezone.now()

    def make_item(self, **overrides):
        values = {
            'seller': self.seller,
            'category': self.category,
            'title': 'Camera',
            'description': 'A camera',
            'starting_price': Decimal('100.00'),
            'min_increment': Decimal('5.00'),
            'start_time': self.start,
            'end_time': self.start + timedelta(days=1),
        }
        values.update(overrides)
        return AuctionItem.objects.create(**values)

    def assertRejected(self, **overrides):
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.make_item(**overrides)

    def test_valid_item_saved(self):
        self.assertEqual(self.make_item().status, AuctionItem.Status.SCHEDULED)

    def test_non_positive_prices_rejected(self):
        self.assertRejected(starting_price=Decimal('0'))
        self.assertRejected(min_increment=Decimal('-1'))

    def test_end_not_after_start_rejected(self):
        self.assertRejected(end_time=self.start)

    def test_iqd_exchange_rate_seeded(self):
        self.assertGreater(ExchangeRate.objects.get(currency='IQD').rate, 0)

    def test_category_name_follows_language(self):
        from django.utils import translation

        with translation.override('ar'):
            self.assertEqual(self.category.display_name, 'إلكترونيات')
        with translation.override('en'):
            self.assertEqual(self.category.display_name, 'Electronics')


class LanguageTests(TestCase):
    def test_default_is_english_left_to_right(self):
        response = self.client.get(reverse('home'))
        self.assertContains(response, 'dir="ltr"')
        self.assertContains(response, 'css/bootstrap.min.css')

    def test_switch_to_arabic_right_to_left(self):
        self.client.post(reverse('set_language'), {'language': 'ar', 'next': '/'})
        response = self.client.get(reverse('home'))
        self.assertContains(response, 'dir="rtl"')
        self.assertContains(response, 'css/bootstrap.rtl.min.css')
        self.assertContains(response, 'المزادات الحالية')


# --- Phase 3: listings and images -------------------------------------------

import shutil
import tempfile
from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.template import Context, RequestContext, Template
from django.test import override_settings
from django.utils import translation
from PIL import Image

from .models import Bid, ItemImage
from .templatetags.money import format_money

TEST_MEDIA = tempfile.mkdtemp(prefix='mazad-test-media-')


def tearDownModule():
    shutil.rmtree(TEST_MEDIA, ignore_errors=True)


def photo(name='photo.png'):
    buffer = BytesIO()
    Image.new('RGB', (40, 30), (37, 99, 235)).save(buffer, format='PNG')
    return SimpleUploadedFile(name, buffer.getvalue(), content_type='image/png')


def local(dt):
    return timezone.localtime(dt).strftime('%Y-%m-%dT%H:%M')


@override_settings(MEDIA_ROOT=TEST_MEDIA)
class ListingTestBase(TestCase):
    def setUp(self):
        self.seller = make_user('seller', role=User.Role.SELLER)
        self.other_seller = make_user('seller_b', role=User.Role.SELLER)
        self.buyer = make_user('buyer')
        self.category = Category.objects.get(name='Electronics')  # seeded by migration 0003
        self.now = timezone.now()

    def listing_data(self, **overrides):
        data = {
            'title': 'Vintage camera',
            'description': 'Film camera in good condition.',
            'category': self.category.pk,
            'starting_price': '100.00',
            'min_increment': '5.00',
            'start_time': local(self.now - timedelta(minutes=5)),
            'end_time': local(self.now + timedelta(days=2)),
            'images': [photo('a.png'), photo('b.png')],
        }
        data.update(overrides)
        return data

    def make_item(self, seller=None, **overrides):
        values = {
            'seller': seller or self.seller,
            'category': self.category,
            'title': 'Laptop',
            'description': 'A laptop',
            'starting_price': Decimal('100.00'),
            'min_increment': Decimal('5.00'),
            'start_time': self.now - timedelta(hours=1),
            'end_time': self.now + timedelta(days=1),
            'status': AuctionItem.Status.ACTIVE,
        }
        values.update(overrides)
        item = AuctionItem.objects.create(**values)
        ItemImage.objects.create(item=item, image=photo())
        return item


class CreateListingTests(ListingTestBase):
    def test_seller_publishes_listing_with_photos(self):
        self.client.force_login(self.seller)
        response = self.client.post(reverse('create_auction'), self.listing_data())
        item = AuctionItem.objects.get(title='Vintage camera')
        self.assertRedirects(response, reverse('item_detail', args=[item.pk]))
        self.assertEqual(item.seller, self.seller)
        self.assertEqual(item.status, AuctionItem.Status.ACTIVE)
        self.assertEqual(item.images.count(), 2)
        self.assertTrue(item.images.first().image.name.startswith('auction_items/'))

        # It appears on the home page and on its detail page.
        self.assertContains(self.client.get(reverse('home')), 'Vintage camera')
        detail = self.client.get(reverse('item_detail', args=[item.pk]))
        self.assertContains(detail, 'Film camera in good condition.')
        self.assertContains(detail, '$100.00')

    def test_future_start_is_scheduled(self):
        self.client.force_login(self.seller)
        self.client.post(reverse('create_auction'), self.listing_data(
            start_time=local(self.now + timedelta(days=1)), end_time=local(self.now + timedelta(days=3)),
        ))
        self.assertEqual(AuctionItem.objects.get().status, AuctionItem.Status.SCHEDULED)

    def assertInvalid(self, field, **overrides):
        self.client.force_login(self.seller)
        response = self.client.post(reverse('create_auction'), self.listing_data(**overrides))
        self.assertEqual(response.status_code, 200)
        self.assertIn(field, response.context['form'].errors)
        self.assertFalse(AuctionItem.objects.exists())

    def test_zero_starting_price_rejected(self):
        self.assertInvalid('starting_price', starting_price='0')

    def test_negative_increment_rejected(self):
        self.assertInvalid('min_increment', min_increment='-5')

    def test_end_before_start_rejected(self):
        self.assertInvalid('end_time', end_time=local(self.now - timedelta(hours=1)))

    def test_end_in_past_rejected(self):
        self.assertInvalid(
            'end_time',
            start_time=local(self.now - timedelta(days=2)),
            end_time=local(self.now - timedelta(days=1)),
        )

    def test_photo_required(self):
        self.assertInvalid('images', images=[])

    def test_non_image_file_rejected(self):
        fake = SimpleUploadedFile('virus.png', b'not an image', content_type='image/png')
        self.assertInvalid('images', images=[fake])

    def test_buyer_cannot_create(self):
        self.client.force_login(self.buyer)
        self.assertEqual(self.client.get(reverse('create_auction')).status_code, 403)

    def test_guest_redirected_to_login(self):
        response = self.client.get(reverse('create_auction'))
        self.assertRedirects(response, f"{reverse('login')}?next={reverse('create_auction')}")

    def test_iqd_seller_prices_stored_in_usd(self):
        self.seller.preferred_currency = 'IQD'
        self.seller.save()
        ExchangeRate.objects.filter(currency='IQD').update(rate=Decimal('1310'))
        self.client.force_login(self.seller)
        self.client.post(reverse('create_auction'), self.listing_data(starting_price='131000', min_increment='6550'))
        item = AuctionItem.objects.get()
        self.assertEqual((item.starting_price, item.min_increment), (Decimal('100.00'), Decimal('5.00')))

    def test_iqd_amount_too_small_for_a_cent_rejected(self):
        self.seller.preferred_currency = 'IQD'
        self.seller.save()
        self.assertInvalid('min_increment', min_increment='1')


class EditListingTests(ListingTestBase):
    def test_owner_edits_listing(self):
        item = self.make_item()
        self.client.force_login(self.seller)
        response = self.client.post(reverse('edit_auction', args=[item.pk]), self.listing_data(title='Gaming laptop', images=[]))
        self.assertRedirects(response, reverse('item_detail', args=[item.pk]))
        item.refresh_from_db()
        self.assertEqual(item.title, 'Gaming laptop')
        self.assertEqual(item.images.count(), 1)

    def test_other_seller_gets_403(self):
        item = self.make_item()
        self.client.force_login(self.other_seller)
        self.assertEqual(self.client.get(reverse('edit_auction', args=[item.pk])).status_code, 403)
        response = self.client.post(reverse('edit_auction', args=[item.pk]), self.listing_data(title='Hacked'))
        self.assertEqual(response.status_code, 403)
        item.refresh_from_db()
        self.assertEqual(item.title, 'Laptop')

    def test_buyer_gets_403(self):
        item = self.make_item()
        self.client.force_login(self.buyer)
        self.assertEqual(self.client.get(reverse('edit_auction', args=[item.pk])).status_code, 403)

    def test_prices_and_times_locked_after_first_bid(self):
        item = self.make_item()
        Bid.objects.create(item=item, bidder=self.buyer, amount=Decimal('105.00'))
        original_end = item.end_time
        self.client.force_login(self.seller)
        self.client.post(reverse('edit_auction', args=[item.pk]), self.listing_data(
            title='Laptop (updated)', starting_price='1.00', min_increment='1.00',
            end_time=local(self.now + timedelta(days=9)), images=[],
        ))
        item.refresh_from_db()
        self.assertEqual(item.title, 'Laptop (updated)')
        self.assertEqual((item.starting_price, item.min_increment), (Decimal('100.00'), Decimal('5.00')))
        self.assertEqual(item.end_time, original_end)

    def test_remove_photo_but_keep_at_least_one(self):
        item = self.make_item()
        only = item.images.get()
        self.client.force_login(self.seller)
        response = self.client.post(
            reverse('edit_auction', args=[item.pk]), self.listing_data(images=[], remove_images=[only.pk])
        )
        self.assertIn('images', response.context['form'].errors)

        self.client.post(
            reverse('edit_auction', args=[item.pk]), self.listing_data(images=[photo('new.png')], remove_images=[only.pk])
        )
        self.assertEqual(list(item.images.values_list('image', flat=True)), [item.images.get().image.name])
        self.assertFalse(ItemImage.objects.filter(pk=only.pk).exists())

    def test_ended_auction_cannot_be_edited(self):
        item = self.make_item(start_time=self.now - timedelta(days=2), end_time=self.now - timedelta(minutes=1))
        self.client.force_login(self.seller)
        response = self.client.get(reverse('edit_auction', args=[item.pk]))
        self.assertRedirects(response, reverse('item_detail', args=[item.pk]))


class HomeSearchTests(ListingTestBase):
    def setUp(self):
        super().setUp()
        self.books = Category.objects.get(name='Books')
        self.camera = self.make_item(title='Canon camera', description='Mirrorless body')
        self.novel = self.make_item(title='Old novel', category=self.books, starting_price=Decimal('20.00'))
        Bid.objects.create(item=self.camera, bidder=self.buyer, amount=Decimal('300.00'))

    def titles(self, **params):
        response = self.client.get(reverse('home'), params)
        return {item.title for item in response.context['page'].object_list}

    def test_text_search_title_and_description(self):
        self.assertEqual(self.titles(q='novel'), {'Old novel'})
        self.assertEqual(self.titles(q='mirrorless'), {'Canon camera'})

    def test_category_filter(self):
        self.assertEqual(self.titles(category=self.books.pk), {'Old novel'})

    def test_price_filter_uses_current_price(self):
        self.assertEqual(self.titles(min_price='200'), {'Canon camera'})  # 300 bid, start was 100
        self.assertEqual(self.titles(max_price='150'), {'Old novel'})

    def test_price_filter_in_iqd(self):
        self.buyer.preferred_currency = 'IQD'
        self.buyer.save()
        self.client.force_login(self.buyer)
        self.assertEqual(self.titles(min_price=str(200 * 1310)), {'Canon camera'})

    def test_min_above_max_shows_error(self):
        response = self.client.get(reverse('home'), {'min_price': '10', 'max_price': '5'})
        self.assertTrue(response.context['form'].errors)

    def test_removed_and_ended_items_hidden(self):
        self.make_item(title='Removed item', status=AuctionItem.Status.REMOVED)
        self.make_item(title='Ended item', start_time=self.now - timedelta(days=2), end_time=self.now - timedelta(seconds=1))
        self.make_item(title='Closed item', status=AuctionItem.Status.CLOSED)
        self.assertEqual(self.titles(), {'Canon camera', 'Old novel'})

    def test_scheduled_items_listed(self):
        self.make_item(title='Next week', start_time=self.now + timedelta(days=7), end_time=self.now + timedelta(days=8),
                       status=AuctionItem.Status.SCHEDULED)
        self.assertIn('Next week', self.titles())


class ItemDetailTests(ListingTestBase):
    def test_shows_highest_bid_status_and_time(self):
        item = self.make_item()
        Bid.objects.create(item=item, bidder=self.buyer, amount=Decimal('120.00'))
        response = self.client.get(reverse('item_detail', args=[item.pk]))
        self.assertContains(response, '$120.00')
        self.assertContains(response, 'Current highest bid')
        self.assertContains(response, 'Live')
        self.assertContains(response, 'Ends in')

    def test_ended_but_not_closed_shows_pending(self):
        item = self.make_item(start_time=self.now - timedelta(days=2), end_time=self.now - timedelta(minutes=1))
        self.assertContains(self.client.get(reverse('item_detail', args=[item.pk])), 'result pending')

    def test_removed_item_hidden_from_public(self):
        item = self.make_item(status=AuctionItem.Status.REMOVED)
        self.assertEqual(self.client.get(reverse('item_detail', args=[item.pk])).status_code, 404)
        self.client.force_login(self.seller)
        self.assertEqual(self.client.get(reverse('item_detail', args=[item.pk])).status_code, 200)

    def test_edit_button_only_for_owner(self):
        item = self.make_item()
        edit_url = reverse('edit_auction', args=[item.pk])
        self.assertNotContains(self.client.get(reverse('item_detail', args=[item.pk])), edit_url)
        self.client.force_login(self.seller)
        self.assertContains(self.client.get(reverse('item_detail', args=[item.pk])), edit_url)


class MoneyTests(TestCase):
    def test_format(self):
        self.assertEqual(format_money(Decimal('1250.5'), 'USD'), '$1,250.50')
        with translation.override('en'):
            self.assertEqual(format_money(Decimal('1637500'), 'IQD'), '1,637,500 IQD')
        with translation.override('ar'):
            self.assertEqual(format_money(Decimal('1637500'), 'IQD'), '1,637,500 د.ع')

    def test_conversion_rounding(self):
        rate = Decimal('1310')
        self.assertEqual(ExchangeRate.to_usd(Decimal('137550'), 'IQD', rate), Decimal('105.00'))
        self.assertEqual(ExchangeRate.from_usd(Decimal('105.01'), 'IQD', rate, round_up=True), Decimal('137564'))
        # A minimum shown rounded up always converts back to at least the USD minimum.
        for cents in range(10000, 10100):
            minimum = Decimal(cents) / 100
            shown = ExchangeRate.from_usd(minimum, 'IQD', rate, round_up=True)
            self.assertGreaterEqual(ExchangeRate.to_usd(shown, 'IQD', rate), minimum)

    def test_tag_uses_viewer_currency(self):
        user = make_user('iqd_user', preferred_currency='IQD')
        request = RequestFactory().get('/')
        request.user = user
        rendered = Template('{% load money %}{% money amount %}').render(
            RequestContext(request, {'amount': Decimal('100')})
        )
        self.assertEqual(rendered, '131,000 IQD')
        guest = Template('{% load money %}{% money amount %}').render(Context({'amount': Decimal('100')}))
        self.assertEqual(guest, '$100.00')


# --- Phase 4: bidding engine ------------------------------------------------

from unittest import mock

from .models import Notification


class BiddingTestBase(ListingTestBase):
    def setUp(self):
        super().setUp()
        self.buyer2 = make_user('buyer2')
        self.admin = make_user('admin', role=User.Role.ADMIN)
        # Starting price $100, increment $5 — the brief's worked example.
        self.item = self.make_item()

    def bid(self, user, amount, item=None):
        self.client.force_login(user)
        return self.client.post(reverse('place_bid', args=[(item or self.item).pk]), {'amount': str(amount)}, follow=True)

    def amounts(self, item=None):
        return list((item or self.item).bids.order_by('timestamp').values_list('amount', flat=True))

    def last_message(self, response):
        return str(list(response.context['messages'])[-1])


class BidValidationTests(BiddingTestBase):
    def test_brief_worked_example(self):
        cases = [
            (self.buyer, '100', False),   # minimum is 105
            (self.buyer, '103', False),
            (self.buyer, '105', True),
            (self.buyer2, '110', True),
            (self.buyer, '108', False),   # 110 already accepted → minimum 115
        ]
        for user, amount, accepted in cases:
            with self.subTest(amount=amount):
                before = self.item.bids.count()
                self.bid(user, amount)
                self.assertEqual(self.item.bids.count(), before + (1 if accepted else 0))
        self.assertEqual(self.amounts(), [Decimal('105.00'), Decimal('110.00')])

    def test_rejection_message_states_minimum(self):
        response = self.bid(self.buyer, '103')
        self.assertIn('$105.00', self.last_message(response))

    def test_accepted_bid_shown_as_highest(self):
        self.bid(self.buyer, '105')
        response = self.client.get(reverse('item_detail', args=[self.item.pk]))
        self.assertContains(response, '$105.00')
        self.assertContains(response, 'You are the highest bidder')
        self.assertEqual(response.context['minimum_bid'], Decimal('110.00'))

    def test_invalid_amounts_rejected(self):
        for amount in ('abc', '-10', '0', ''):
            with self.subTest(amount=amount):
                self.bid(self.buyer, amount)
        self.assertEqual(self.amounts(), [])

    def test_iqd_bidder_shown_minimum_always_passes(self):
        self.buyer.preferred_currency = 'IQD'
        self.buyer.save()
        self.client.force_login(self.buyer)
        shown = self.client.get(reverse('item_detail', args=[self.item.pk])).context['minimum_bid_input']
        self.assertEqual(shown, Decimal('137550'))  # 105 × 1310
        self.bid(self.buyer, shown)
        self.assertEqual(self.amounts(), [Decimal('105.00')])
        self.bid(self.buyer, shown)  # same amount again is now too low
        self.assertEqual(len(self.amounts()), 1)

    def test_scheduled_item_becomes_active_on_first_bid_after_start(self):
        self.item.status = AuctionItem.Status.SCHEDULED
        self.item.save()
        self.bid(self.buyer, '105')
        self.item.refresh_from_db()
        self.assertEqual(self.item.status, AuctionItem.Status.ACTIVE)


class BidAuthorizationTests(BiddingTestBase):
    def test_seller_cannot_bid_on_own_item(self):
        response = self.bid(self.seller, '200')
        self.assertEqual(self.amounts(), [])
        self.assertIn('own item', self.last_message(response))

    def test_seller_can_bid_on_another_sellers_item(self):
        self.bid(self.other_seller, '105')
        self.assertEqual(self.amounts(), [Decimal('105.00')])

    def test_admin_cannot_bid(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse('place_bid', args=[self.item.pk]), {'amount': '200'})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.amounts(), [])

    def test_guest_cannot_bid(self):
        url = reverse('place_bid', args=[self.item.pk])
        response = self.client.post(url, {'amount': '200'})
        self.assertRedirects(response, f"{reverse('login')}?next={url}", fetch_redirect_response=False)
        self.assertEqual(self.amounts(), [])

    def test_get_not_allowed(self):
        self.client.force_login(self.buyer)
        self.assertEqual(self.client.get(reverse('place_bid', args=[self.item.pk])).status_code, 405)

    def test_bid_without_csrf_token_rejected(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.buyer)
        response = client.post(reverse('place_bid', args=[self.item.pk]), {'amount': '200'})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.amounts(), [])

    def test_item_page_bid_controls_by_role(self):
        url = reverse('item_detail', args=[self.item.pk])
        self.assertContains(self.client.get(url), 'Log in to place a bid')
        self.client.force_login(self.buyer)
        self.assertContains(self.client.get(url), reverse('place_bid', args=[self.item.pk]))
        self.client.force_login(self.seller)
        self.assertContains(self.client.get(url), 'You cannot bid on your own item')
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(url), 'Administrators cannot place bids')


class BidBoundaryTests(BiddingTestBase):
    def bid_at(self, moment, amount='105'):
        with mock.patch.object(timezone, 'now', return_value=moment):
            return self.bid(self.buyer, amount)

    def test_bid_exactly_at_end_time_rejected(self):
        response = self.bid_at(self.item.end_time)
        self.assertEqual(self.amounts(), [])
        self.assertIn('ended', self.last_message(response))

    def test_bid_after_end_time_rejected_before_closure_runs(self):
        self.bid_at(self.item.end_time + timedelta(seconds=1))
        self.assertEqual(self.amounts(), [])
        self.item.refresh_from_db()
        self.assertEqual(self.item.status, AuctionItem.Status.ACTIVE)  # close_auctions has not run

    def test_bid_one_second_before_end_accepted(self):
        self.bid_at(self.item.end_time - timedelta(seconds=1))
        self.assertEqual(self.amounts(), [Decimal('105.00')])

    def test_bid_before_start_time_rejected(self):
        response = self.bid_at(self.item.start_time - timedelta(seconds=1))
        self.assertEqual(self.amounts(), [])
        self.assertIn('not started', self.last_message(response))

    def test_bid_exactly_at_start_time_accepted(self):
        self.bid_at(self.item.start_time)
        self.assertEqual(self.amounts(), [Decimal('105.00')])

    def test_closed_and_removed_items_reject_bids(self):
        for status in (AuctionItem.Status.CLOSED, AuctionItem.Status.NO_WINNER, AuctionItem.Status.REMOVED):
            with self.subTest(status=status):
                AuctionItem.objects.filter(pk=self.item.pk).update(status=status)
                self.bid(self.buyer, '105')
                self.assertEqual(self.amounts(), [])


class BidNotificationTests(BiddingTestBase):
    def test_seller_and_outbid_bidder_notified(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.bid(self.buyer, '105')
        with self.captureOnCommitCallbacks(execute=True):
            self.bid(self.buyer2, '110')
        kinds = set(Notification.objects.values_list('user__username', 'kind'))
        self.assertEqual(kinds, {('seller', 'new_bid'), ('buyer', 'outbid')})
        self.assertEqual(Notification.objects.filter(user=self.seller).count(), 2)

    def test_raising_own_bid_does_not_notify_yourself(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.bid(self.buyer, '105')
            self.bid(self.buyer, '110')
        self.assertFalse(Notification.objects.filter(user=self.buyer).exists())

    def test_rejected_bid_creates_no_notification(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.bid(self.buyer, '100')
        self.assertFalse(Notification.objects.exists())


class AuctionStatusEndpointTests(BiddingTestBase):
    def test_json_fields(self):
        Bid.objects.create(item=self.item, bidder=self.buyer, amount=Decimal('120.00'))
        data = self.client.get(reverse('auction_status', args=[self.item.pk])).json()
        self.assertEqual(data['highest_bid'], '120.00')
        self.assertEqual(data['highest_bid_display'], '$120.00')
        self.assertEqual(data['bid_count'], 1)
        self.assertEqual(data['status'], 'active')
        self.assertEqual(data['minimum_bid_display'], '$125.00')
        self.assertTrue(data['is_open'])
        for key in ('end_time', 'server_time', 'start_time'):
            self.assertIn(key, data)
        self.assertEqual(data['bids'][0]['bidder'], 'b***r')  # other users are masked

    def test_own_bid_marked_you(self):
        Bid.objects.create(item=self.item, bidder=self.buyer, amount=Decimal('120.00'))
        self.client.force_login(self.buyer)
        data = self.client.get(reverse('auction_status', args=[self.item.pk])).json()
        self.assertEqual(data['bids'][0]['bidder'], 'You')
        self.assertTrue(data['you_are_highest'])

    def test_no_bids_shows_starting_price(self):
        data = self.client.get(reverse('auction_status', args=[self.item.pk])).json()
        self.assertIsNone(data['highest_bid'])
        self.assertEqual(data['highest_bid_display'], '$100.00')

    def test_removed_item_404(self):
        AuctionItem.objects.filter(pk=self.item.pk).update(status=AuctionItem.Status.REMOVED)
        self.assertEqual(self.client.get(reverse('auction_status', args=[self.item.pk])).status_code, 404)


class BiddingHistoryTests(BiddingTestBase):
    def test_dashboard_lists_bids_with_highest_status(self):
        self.bid(self.buyer, '105')
        self.bid(self.buyer2, '110')
        self.bid(self.buyer, '120')
        self.client.force_login(self.buyer)
        response = self.client.get(reverse('dashboard'))
        rows = [(b.amount, b.amount == b.item_top) for b in response.context['bids_page'].object_list]
        self.assertEqual(rows, [(Decimal('120.00'), True), (Decimal('105.00'), False)])
        self.assertContains(response, 'Highest bid')
        self.assertContains(response, 'You were outbid')
        self.assertContains(response, 'Bid again')

    def test_dashboard_requires_login(self):
        response = self.client.get(reverse('dashboard'))
        self.assertRedirects(response, f"{reverse('login')}?next={reverse('dashboard')}")


# --- Phase 5: closure and winner selection ----------------------------------

from io import StringIO


class CloseAuctionsTests(BiddingTestBase):
    def run_command(self):
        out = StringIO()
        call_command('close_auctions', stdout=out)
        return out.getvalue()

    def end_item(self, item=None):
        item = item or self.item
        AuctionItem.objects.filter(pk=item.pk).update(end_time=timezone.now() - timedelta(seconds=1))

    def test_closes_with_highest_bidder_as_winner(self):
        Bid.objects.create(item=self.item, bidder=self.buyer, amount=Decimal('105.00'))
        Bid.objects.create(item=self.item, bidder=self.buyer2, amount=Decimal('150.00'))
        Bid.objects.create(item=self.item, bidder=self.buyer, amount=Decimal('130.00'))
        self.end_item()
        output = self.run_command()
        self.item.refresh_from_db()
        self.assertEqual(self.item.status, AuctionItem.Status.CLOSED)
        self.assertEqual(self.item.winner, self.buyer2)
        self.assertEqual(self.item.final_price, Decimal('150.00'))
        self.assertIn('closed 1 with a winner', output)
        self.assertEqual(
            set(Notification.objects.values_list('user__username', 'kind')),
            {('buyer2', 'won'), ('seller', 'sold')},
        )

    def test_no_bids_means_no_winner(self):
        self.end_item()
        self.run_command()
        self.item.refresh_from_db()
        self.assertEqual(self.item.status, AuctionItem.Status.NO_WINNER)
        self.assertIsNone(self.item.winner)
        self.assertIsNone(self.item.final_price)
        self.assertEqual(list(Notification.objects.values_list('user__username', 'kind')), [('seller', 'no_winner')])

    def test_running_twice_changes_nothing_the_second_time(self):
        Bid.objects.create(item=self.item, bidder=self.buyer, amount=Decimal('105.00'))
        self.end_item()
        self.run_command()
        output = self.run_command()
        self.assertIn('closed 0 with a winner, 0 with no winner', output)
        self.assertEqual(Notification.objects.count(), 2)
        self.item.refresh_from_db()
        self.assertEqual((self.item.winner, self.item.final_price), (self.buyer, Decimal('105.00')))

    def test_running_auctions_are_left_alone(self):
        Bid.objects.create(item=self.item, bidder=self.buyer, amount=Decimal('105.00'))
        self.run_command()
        self.item.refresh_from_db()
        self.assertEqual(self.item.status, AuctionItem.Status.ACTIVE)
        self.assertIsNone(self.item.winner)

    def test_removed_auctions_are_not_closed(self):
        Bid.objects.create(item=self.item, bidder=self.buyer, amount=Decimal('105.00'))
        AuctionItem.objects.filter(pk=self.item.pk).update(status=AuctionItem.Status.REMOVED)
        self.end_item()
        self.run_command()
        self.item.refresh_from_db()
        self.assertEqual(self.item.status, AuctionItem.Status.REMOVED)
        self.assertIsNone(self.item.winner)

    def test_scheduled_items_start_when_due(self):
        upcoming = self.make_item(title='Soon', status=AuctionItem.Status.SCHEDULED,
                                  start_time=self.now - timedelta(seconds=5), end_time=self.now + timedelta(days=1))
        later = self.make_item(title='Later', status=AuctionItem.Status.SCHEDULED,
                               start_time=self.now + timedelta(days=1), end_time=self.now + timedelta(days=2))
        self.assertIn('started 1', self.run_command())
        upcoming.refresh_from_db()
        later.refresh_from_db()
        self.assertEqual(upcoming.status, AuctionItem.Status.ACTIVE)
        self.assertEqual(later.status, AuctionItem.Status.SCHEDULED)

    def test_scheduled_item_that_already_ended_is_closed(self):
        missed = self.make_item(title='Missed', status=AuctionItem.Status.SCHEDULED,
                                start_time=self.now - timedelta(days=2), end_time=self.now - timedelta(days=1))
        self.run_command()
        missed.refresh_from_db()
        self.assertEqual(missed.status, AuctionItem.Status.NO_WINNER)

    def test_bids_after_closure_still_rejected(self):
        self.end_item()
        self.run_command()
        self.bid(self.buyer, '500')
        self.assertEqual(self.amounts(), [])


class ResultDisplayTests(BiddingTestBase):
    def close_with_winner(self):
        Bid.objects.create(item=self.item, bidder=self.buyer, amount=Decimal('105.00'))
        Bid.objects.create(item=self.item, bidder=self.buyer2, amount=Decimal('140.00'))
        AuctionItem.objects.filter(pk=self.item.pk).update(end_time=timezone.now() - timedelta(seconds=1))
        call_command('close_auctions', stdout=StringIO())

    def page(self, user=None):
        if user:
            self.client.force_login(user)
        return self.client.get(reverse('item_detail', args=[self.item.pk]))

    def test_winner_sees_congratulations(self):
        self.close_with_winner()
        response = self.page(self.buyer2)
        self.assertContains(response, 'You won this auction')
        self.assertContains(response, '$140.00')
        self.assertContains(response, 'Winning bid')

    def test_seller_sees_sold_and_winner_name(self):
        self.close_with_winner()
        response = self.page(self.seller)
        self.assertContains(response, 'Your item has been sold')
        self.assertContains(response, '<b>buyer2</b>', html=True)

    def test_others_see_masked_winner(self):
        self.close_with_winner()
        response = self.page(self.buyer)
        self.assertContains(response, 'This auction has closed')
        self.assertContains(response, '<b>b***2</b>', html=True)
        self.assertNotContains(response, reverse('place_bid', args=[self.item.pk]))

    def test_no_winner_message(self):
        AuctionItem.objects.filter(pk=self.item.pk).update(end_time=timezone.now() - timedelta(seconds=1))
        call_command('close_auctions', stdout=StringIO())
        self.assertContains(self.page(), 'ended without any bids')

    def test_pending_before_command_runs(self):
        AuctionItem.objects.filter(pk=self.item.pk).update(end_time=timezone.now() - timedelta(seconds=1))
        self.assertContains(self.page(), 'result will appear here')

    def test_status_endpoint_reports_closed(self):
        self.close_with_winner()
        data = self.client.get(reverse('auction_status', args=[self.item.pk])).json()
        self.assertEqual(data['status'], 'closed')
        self.assertFalse(data['is_open'])

    def test_results_page_for_buyers(self):
        self.close_with_winner()
        self.client.force_login(self.buyer2)
        response = self.client.get(reverse('results'))
        self.assertContains(response, 'Won')
        self.client.force_login(self.buyer)
        response = self.client.get(reverse('results'))
        self.assertContains(response, 'Lost')
        self.assertEqual([item.my_top for item, _ in response.context['bid_rows']], [Decimal('105.00')])

    def test_results_page_for_seller_and_admin(self):
        self.close_with_winner()
        self.client.force_login(self.seller)
        response = self.client.get(reverse('results'))
        self.assertContains(response, 'Your sales')
        self.assertContains(response, 'Sold')
        self.client.force_login(self.admin)
        response = self.client.get(reverse('results'))
        self.assertNotContains(response, 'Your sales')
        self.assertEqual([item.pk for item, _ in response.context['all_rows']], [self.item.pk])

    def test_results_hides_auctions_user_did_not_bid_on(self):
        self.close_with_winner()
        self.client.force_login(self.other_seller)
        response = self.client.get(reverse('results'))
        self.assertEqual(response.context['bid_rows'], [])

    def test_results_requires_login(self):
        response = self.client.get(reverse('results'))
        self.assertRedirects(response, f"{reverse('login')}?next={reverse('results')}")

    def test_dashboard_shows_won_and_lost(self):
        self.close_with_winner()
        self.client.force_login(self.buyer2)
        self.assertContains(self.client.get(reverse('dashboard')), 'Won')
        self.client.force_login(self.buyer)
        self.assertContains(self.client.get(reverse('dashboard')), 'Lost')


# --- Phase 6: dashboards, admin actions, notifications, watchlist, reports ---

class DashboardRoleTests(BiddingTestBase):
    def dashboard(self, user):
        self.client.force_login(user)
        return self.client.get(reverse('dashboard'))

    def test_buyer_sections(self):
        response = self.dashboard(self.buyer)
        for text in ('My bids', 'Won', 'Watchlist', 'Notifications'):
            self.assertContains(response, text)
        for text in ('My listings', 'User management', 'Listing moderation'):
            self.assertNotContains(response, text)

    def test_seller_sections_and_listing_table(self):
        Bid.objects.create(item=self.item, bidder=self.buyer, amount=Decimal('105.00'))
        Bid.objects.create(item=self.item, bidder=self.buyer2, amount=Decimal('110.00'))
        Bid.objects.create(item=self.item, bidder=self.buyer, amount=Decimal('120.00'))
        response = self.dashboard(self.seller)
        self.assertContains(response, 'My listings')
        self.assertContains(response, 'User management', count=0)
        row = response.context['listings'].get(pk=self.item.pk)
        self.assertEqual((row.bid_count, row.bidder_count, row.last_bid), (3, 2, Decimal('120.00')))
        self.assertEqual(response.context['seller_stats']['current_listings'], 1)

    def test_seller_total_sales(self):
        sold = self.make_item(title='Sold one', status=AuctionItem.Status.CLOSED, winner=self.buyer,
                              final_price=Decimal('250.00'), start_time=self.now - timedelta(days=3),
                              end_time=self.now - timedelta(days=1))
        self.make_item(title='Sold two', status=AuctionItem.Status.CLOSED, winner=self.buyer,
                       final_price=Decimal('50.00'), start_time=self.now - timedelta(days=3),
                       end_time=self.now - timedelta(days=1))
        stats = self.dashboard(self.seller).context['seller_stats']
        self.assertEqual((stats['total_sales'], stats['items_sold']), (Decimal('300.00'), 2))
        self.assertTrue(sold)

    def test_admin_sections_and_stats(self):
        Bid.objects.create(item=self.item, bidder=self.buyer, amount=Decimal('105.00'))
        response = self.dashboard(self.admin)
        for text in ('User management', 'Listing moderation', 'Exchange rate', 'New users per month'):
            self.assertContains(response, text)
        self.assertNotContains(response, 'My bidding history')
        stats = response.context['admin_stats']
        self.assertEqual(stats['total'], User.objects.count())
        self.assertEqual((stats['live_auctions'], stats['bids'], stats['closed_auctions']), (1, 1, 0))
        growth = response.context['user_growth']
        self.assertEqual(len(growth), 6)
        self.assertEqual(growth[-1]['count'], User.objects.count())  # everyone joined this month
        self.assertEqual(growth[-1]['height'], 100)

    def test_admin_sees_overdue_closure_warning(self):
        AuctionItem.objects.filter(pk=self.item.pk).update(end_time=timezone.now() - timedelta(minutes=5))
        response = self.dashboard(self.admin)
        self.assertEqual(response.context['overdue_count'], 1)
        self.assertContains(response, 'close_auctions task is running')


class NotificationTests(BiddingTestBase):
    def test_notifications_listed_with_unread_count(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.bid(self.buyer, '105')
            self.bid(self.buyer2, '110')
        self.client.force_login(self.buyer)
        response = self.client.get(reverse('dashboard'))
        self.assertEqual(response.context['unread_count'], 1)
        self.assertContains(response, 'You were outbid on “Laptop”.')

    def test_text_follows_language(self):
        note = Notification.objects.create(user=self.buyer, item=self.item, kind=Notification.Kind.WON)
        with translation.override('en'):
            self.assertEqual(note.text(), 'You won the auction for “Laptop”.')
        with translation.override('ar'):
            self.assertIn('Laptop', note.text())
            self.assertNotIn('You won', note.text())

    def test_mark_all_read_only_affects_own(self):
        Notification.objects.create(user=self.buyer, item=self.item, kind=Notification.Kind.OUTBID)
        Notification.objects.create(user=self.seller, item=self.item, kind=Notification.Kind.NEW_BID)
        self.client.force_login(self.buyer)
        response = self.client.post(reverse('mark_notifications_read'))
        self.assertRedirects(response, reverse('dashboard') + '#notifications', fetch_redirect_response=False)
        self.assertFalse(Notification.objects.filter(user=self.buyer, is_read=False).exists())
        self.assertTrue(Notification.objects.filter(user=self.seller, is_read=False).exists())

    def test_mark_read_requires_post_and_login(self):
        self.assertEqual(self.client.post(reverse('mark_notifications_read')).status_code, 302)
        self.client.force_login(self.buyer)
        self.assertEqual(self.client.get(reverse('mark_notifications_read')).status_code, 405)


class AdminActionTests(BiddingTestBase):
    def test_admin_deactivates_and_reactivates_user(self):
        self.client.force_login(self.admin)
        self.client.post(reverse('toggle_user', args=[self.buyer.pk]))
        self.buyer.refresh_from_db()
        self.assertFalse(self.buyer.is_active)
        self.client.post(reverse('toggle_user', args=[self.buyer.pk]))
        self.buyer.refresh_from_db()
        self.assertTrue(self.buyer.is_active)

    def test_admin_accounts_cannot_be_toggled(self):
        other_admin = make_user('admin2', role=User.Role.ADMIN)
        self.client.force_login(self.admin)
        self.client.post(reverse('toggle_user', args=[other_admin.pk]))
        other_admin.refresh_from_db()
        self.assertTrue(other_admin.is_active)

    def test_non_admins_cannot_use_admin_actions(self):
        actions = [
            reverse('toggle_user', args=[self.buyer2.pk]),
            reverse('remove_listing', args=[self.item.pk]),
            reverse('update_exchange_rate'),
        ]
        for user in (self.buyer, self.seller):
            self.client.force_login(user)
            for url in actions:
                with self.subTest(user=user.username, url=url):
                    self.assertEqual(self.client.post(url, {'rate': '1'}).status_code, 403)
        self.client.logout()
        for url in actions:
            self.assertEqual(self.client.post(url).status_code, 302)  # guests go to login
        self.buyer2.refresh_from_db()
        self.item.refresh_from_db()
        self.assertTrue(self.buyer2.is_active)
        self.assertEqual(self.item.status, AuctionItem.Status.ACTIVE)
        self.assertEqual(ExchangeRate.objects.get().rate, Decimal('1310'))

    def test_admin_actions_require_post(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse('toggle_user', args=[self.buyer.pk])).status_code, 405)
        self.assertEqual(self.client.get(reverse('remove_listing', args=[self.item.pk])).status_code, 405)

    def test_remove_listing(self):
        self.client.force_login(self.admin)
        self.client.post(reverse('remove_listing', args=[self.item.pk]))
        self.item.refresh_from_db()
        self.assertEqual(self.item.status, AuctionItem.Status.REMOVED)
        self.client.logout()
        self.assertNotIn(self.item, self.client.get(reverse('home')).context['page'].object_list)
        self.assertEqual(self.client.get(reverse('item_detail', args=[self.item.pk])).status_code, 404)

    def test_remove_ignores_external_next(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse('remove_listing', args=[self.item.pk]), {'next': 'https://evil.example/'})
        self.assertEqual(response.url, reverse('dashboard') + '#listings')

    def test_update_exchange_rate(self):
        self.client.force_login(self.admin)
        self.client.post(reverse('update_exchange_rate'), {'rate': '1500'})
        rate = ExchangeRate.objects.get(currency='IQD')
        self.assertEqual((rate.rate, rate.updated_by), (Decimal('1500'), self.admin))
        # Display changes for IQD users; stored USD prices do not.
        self.buyer.preferred_currency = 'IQD'
        self.buyer.save()
        self.client.force_login(self.buyer)
        self.assertContains(self.client.get(reverse('item_detail', args=[self.item.pk])), '150,000 IQD')
        self.item.refresh_from_db()
        self.assertEqual(self.item.starting_price, Decimal('100.00'))

    def test_invalid_exchange_rate_rejected(self):
        self.client.force_login(self.admin)
        for value in ('0', '-5', 'abc'):
            self.client.post(reverse('update_exchange_rate'), {'rate': value})
        self.assertEqual(ExchangeRate.objects.get().rate, Decimal('1310'))


class WatchlistTests(BiddingTestBase):
    def test_toggle_watch(self):
        self.client.force_login(self.buyer)
        url = reverse('toggle_watchlist', args=[self.item.pk])
        self.client.post(url)
        self.assertTrue(Watchlist.objects.filter(user=self.buyer, item=self.item).exists())
        self.assertContains(self.client.get(reverse('item_detail', args=[self.item.pk])), 'Watching')
        dashboard = self.client.get(reverse('dashboard'))
        self.assertEqual([entry.item for entry in dashboard.context['watchlist']], [self.item])
        self.client.post(url)
        self.assertFalse(Watchlist.objects.exists())

    def test_guest_cannot_watch(self):
        response = self.client.post(reverse('toggle_watchlist', args=[self.item.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Watchlist.objects.exists())

    def test_removed_item_cannot_be_watched(self):
        AuctionItem.objects.filter(pk=self.item.pk).update(status=AuctionItem.Status.REMOVED)
        self.client.force_login(self.buyer)
        self.assertEqual(self.client.post(reverse('toggle_watchlist', args=[self.item.pk])).status_code, 404)


class ReportListingTests(BiddingTestBase):
    def test_report_notifies_every_active_admin(self):
        inactive_admin = make_user('admin_off', role=User.Role.ADMIN, is_active=False)
        self.client.force_login(self.buyer)
        self.client.post(reverse('report_listing', args=[self.item.pk]), {'reason': 'Looks like a counterfeit.'})
        reports = Notification.objects.filter(kind=Notification.Kind.REPORT)
        self.assertEqual([(n.user, n.item, n.message) for n in reports], [(self.admin, self.item, 'Looks like a counterfeit.')])
        self.assertFalse(reports.filter(user=inactive_admin).exists())

        self.client.force_login(self.admin)
        response = self.client.get(reverse('dashboard'))
        self.assertContains(response, 'Looks like a counterfeit.')
        self.assertContains(response, 'was reported')

    def test_empty_reason_rejected(self):
        self.client.force_login(self.buyer)
        self.client.post(reverse('report_listing', args=[self.item.pk]), {'reason': ''})
        self.assertFalse(Notification.objects.exists())

    def test_seller_cannot_report_own_listing(self):
        self.client.force_login(self.seller)
        response = self.client.post(reverse('report_listing', args=[self.item.pk]), {'reason': 'x'})
        self.assertEqual(response.status_code, 403)

    def test_guest_cannot_report(self):
        response = self.client.post(reverse('report_listing', args=[self.item.pk]), {'reason': 'x'})
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Notification.objects.exists())

    def test_item_page_controls(self):
        url = reverse('item_detail', args=[self.item.pk])
        self.client.force_login(self.buyer)
        response = self.client.get(url)
        self.assertContains(response, 'Report this listing')
        self.assertContains(response, 'Watch')
        self.client.force_login(self.seller)
        self.assertNotContains(self.client.get(url), 'Report this listing')
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(url), 'Remove listing')


# --- Phase 7: functional, concurrency and security --------------------------

import random
import threading
import unittest

from django.conf import settings
from django.db import connection, connections
from django.test import TransactionTestCase


@override_settings(MEDIA_ROOT=TEST_MEDIA)
class EndToEndTests(TestCase):
    """Functional: register → log in → create listing → place a bid → closure → result, all through HTTP."""

    def test_full_auction_flow(self):
        client = self.client
        # Seller registers (and is logged in), then logs out.
        client.post(reverse('register'), {
            'username': 'sam', 'email': 'sam@example.com', 'role': 'seller', 'phone': '07801234567',
            'password1': PASSWORD, 'password2': PASSWORD,
        })
        client.post(reverse('logout'))
        # Buyer registers, then logs out.
        client.post(reverse('register'), {
            'username': 'bea', 'email': 'bea@example.com', 'role': 'buyer', 'phone': '07709876543',
            'password1': PASSWORD, 'password2': PASSWORD,
        })
        client.post(reverse('logout'))

        # Seller logs in with the password and publishes a listing.
        response = client.post(reverse('login'), {'username': 'sam', 'password': PASSWORD})
        # Sellers land on their dashboard.
        self.assertRedirects(response, reverse('landing'), target_status_code=302)
        self.assertRedirects(client.get(reverse('landing')), reverse('dashboard'))
        now = timezone.now()
        response = client.post(reverse('create_auction'), {
            'title': 'Desk lamp', 'description': 'Brass desk lamp.',
            'category': Category.objects.get(name='Furniture').pk,
            'starting_price': '100.00', 'min_increment': '5.00',
            'start_time': local(now - timedelta(minutes=1)), 'end_time': local(now + timedelta(days=1)),
            'images': [photo()],
        })
        item = AuctionItem.objects.get(title='Desk lamp')
        self.assertRedirects(response, reverse('item_detail', args=[item.pk]))
        client.post(reverse('logout'))

        # Buyer logs in, sees the item on the home page and bids.
        client.post(reverse('login'), {'username': 'bea', 'password': PASSWORD})
        self.assertContains(client.get(reverse('home')), 'Desk lamp')
        response = client.post(reverse('place_bid', args=[item.pk]), {'amount': '105'}, follow=True)
        self.assertContains(response, 'You are now the highest bidder')

        # The auction ends and the scheduled command closes it.
        AuctionItem.objects.filter(pk=item.pk).update(end_time=timezone.now() - timedelta(seconds=1))
        call_command('close_auctions', stdout=StringIO())
        self.assertContains(client.get(reverse('item_detail', args=[item.pk])), 'You won this auction')
        self.assertContains(client.get(reverse('results')), 'Won')


@unittest.skipUnless(connection.vendor == 'postgresql', 'Row locking is only meaningful on PostgreSQL (set DJANGO_DB_NAME).')
class ConcurrentBiddingTests(TransactionTestCase):
    """Concurrency (PROJECT_PLAN.md §13): simultaneous bids never both pass against the same old highest bid."""

    serialized_rollback = True  # keep the seeded categories and exchange rate for later tests

    def setUp(self):
        self.seller = make_user('c_seller', role=User.Role.SELLER)
        now = timezone.now()
        self.item = AuctionItem.objects.create(
            seller=self.seller, category=Category.objects.get_or_create(name='Electronics', defaults={'name_ar': 'إلكترونيات'})[0],
            title='Contested', description='x', starting_price=Decimal('100.00'), min_increment=Decimal('5.00'),
            start_time=now - timedelta(hours=1), end_time=now + timedelta(hours=1), status=AuctionItem.Status.ACTIVE,
        )

    def bid_simultaneously(self, amounts):
        """Each amount is posted by its own user in its own thread, all released at the same moment."""
        clients = []
        for index, amount in enumerate(amounts):
            client = Client()
            client.force_login(make_user(f'c_buyer{index}'))
            clients.append((client, amount))
        barrier = threading.Barrier(len(clients))
        errors = []

        def worker(client, amount):
            try:
                barrier.wait()
                response = client.post(reverse('place_bid', args=[self.item.pk]), {'amount': str(amount)})
                if response.status_code != 302:
                    errors.append(response.status_code)
            except Exception as exc:  # surfaced in the assertion below
                errors.append(repr(exc))
            finally:
                connections.close_all()

        threads = [threading.Thread(target=worker, args=pair) for pair in clients]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(errors, [])
        return list(Bid.objects.filter(item=self.item).order_by('timestamp', 'id').values_list('amount', flat=True))

    def test_same_amount_at_once_only_one_accepted(self):
        accepted = self.bid_simultaneously([Decimal('105.00')] * 12)
        self.assertEqual(accepted, [Decimal('105.00')])

    def test_mixed_amounts_keep_the_increment_rule(self):
        amounts = [Decimal(100 + 5 * step) for step in range(1, 16)]  # 105 … 175
        random.Random(7).shuffle(amounts)
        accepted = self.bid_simultaneously(amounts)
        self.assertTrue(accepted)
        previous = Decimal('100.00')
        for amount in accepted:  # in the order they were saved
            self.assertGreaterEqual(amount, previous + Decimal('5.00'))
            previous = amount
        self.assertEqual(self.item.bids.count(), len(set(accepted)))


class SecurityTests(BiddingTestBase):
    def test_protected_urls_redirect_guests_to_login(self):
        get_urls = [
            reverse('dashboard'), reverse('results'), reverse('profile'),
            reverse('create_auction'), reverse('edit_auction', args=[self.item.pk]),
        ]
        post_urls = [
            reverse('place_bid', args=[self.item.pk]), reverse('toggle_watchlist', args=[self.item.pk]),
            reverse('report_listing', args=[self.item.pk]), reverse('mark_notifications_read'),
            reverse('toggle_user', args=[self.buyer.pk]), reverse('remove_listing', args=[self.item.pk]),
            reverse('update_exchange_rate'),
        ]
        for url in get_urls:
            with self.subTest(url=url):
                self.assertRedirects(self.client.get(url), f"{reverse('login')}?next={url}", fetch_redirect_response=False)
        for url in post_urls:
            with self.subTest(url=url):
                response = self.client.post(url)
                self.assertEqual(response.status_code, 302)
                self.assertTrue(response.url.startswith(reverse('login')))

    def test_post_endpoints_reject_missing_csrf_token(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.admin)
        for url in (
            reverse('remove_listing', args=[self.item.pk]), reverse('toggle_user', args=[self.buyer.pk]),
            reverse('update_exchange_rate'), reverse('mark_notifications_read'), reverse('logout'),
        ):
            with self.subTest(url=url):
                self.assertEqual(client.post(url, {'rate': '2000'}).status_code, 403)
        client.force_login(self.buyer)
        for url in (reverse('toggle_watchlist', args=[self.item.pk]), reverse('report_listing', args=[self.item.pk]),
                    reverse('create_auction'), reverse('profile')):
            with self.subTest(url=url):
                self.assertEqual(client.post(url, {'reason': 'x'}).status_code, 403)
        self.item.refresh_from_db()
        self.assertEqual(self.item.status, AuctionItem.Status.ACTIVE)

    def test_user_content_is_html_escaped(self):
        AuctionItem.objects.filter(pk=self.item.pk).update(
            title='<script>alert(1)</script>', description='<img src=x onerror=alert(2)>'
        )
        for url in (reverse('home'), reverse('item_detail', args=[self.item.pk])):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertNotContains(response, '<script>alert(1)</script>')
                self.assertContains(response, '&lt;script&gt;alert(1)&lt;/script&gt;')
                self.assertNotContains(response, '<img src=x onerror=alert(2)>')

    def test_search_input_is_not_injected(self):
        response = self.client.get(reverse('home'), {'q': "' OR 1=1 --"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context['page'].object_list), [])

    def test_session_cookie_settings(self):
        self.assertTrue(settings.SESSION_COOKIE_HTTPONLY)
        self.client.post(reverse('login'), {'username': 'buyer', 'password': PASSWORD})
        self.assertTrue(self.client.cookies['sessionid']['httponly'])

    def test_clickjacking_protection_header(self):
        self.assertEqual(self.client.get(reverse('home'))['X-Frame-Options'], 'DENY')


class BidHistoryStorageTests(BiddingTestBase):
    """Database: every accepted bid is stored with its item, bidder, amount and time; rejected bids are not."""

    def test_bid_rows(self):
        before = timezone.now()
        self.bid(self.buyer, '105')
        self.bid(self.buyer2, '107')   # rejected (minimum 110)
        self.bid(self.buyer2, '110')
        rows = list(Bid.objects.order_by('timestamp').values_list('item_id', 'bidder__username', 'amount'))
        self.assertEqual(rows, [(self.item.pk, 'buyer', Decimal('105.00')), (self.item.pk, 'buyer2', Decimal('110.00'))])
        for bid in Bid.objects.all():
            self.assertGreaterEqual(bid.timestamp, before)
        self.assertEqual(self.item.highest_bid_amount(), Decimal('110.00'))


# --- Phase 8: deployment settings and error handling ------------------------

import os
import subprocess
import sys
from pathlib import Path

from django.template.loader import render_to_string

PROJECT_DIR = Path(__file__).resolve().parent.parent


def run_manage(*args, **env):
    """Run manage.py in a fresh process with extra environment variables (settings are read at import)."""
    environment = {**os.environ, **env}
    for name in ('DJANGO_DB_NAME',):  # keep the subprocess on SQLite
        environment.pop(name, None)
    return subprocess.run(
        [sys.executable, 'manage.py', *args], cwd=PROJECT_DIR, env=environment,
        capture_output=True, text=True, timeout=120,
    )


class ErrorPageTests(BiddingTestBase):
    def test_404_page(self):
        response = self.client.get('/no-such-page/')
        self.assertEqual(response.status_code, 404)
        self.assertContains(response, 'Page not found', status_code=404)
        self.assertContains(response, reverse('home'), status_code=404)

    def test_403_page(self):
        self.client.force_login(self.buyer)
        response = self.client.get(reverse('create_auction'))
        self.assertContains(response, 'Access denied', status_code=403)

    def test_500_page_renders_without_request_context(self):
        html = render_to_string('500.html')
        self.assertIn('Something went wrong', html)


class DeploymentSettingsTests(TestCase):
    def test_debug_off_requires_secret_key(self):
        result = run_manage('check', DJANGO_DEBUG='false', DJANGO_SECRET_KEY='')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('DJANGO_SECRET_KEY', result.stderr)

    def test_debug_off_with_https_passes_deploy_check(self):
        env = dict(
            DJANGO_DEBUG='false', DJANGO_HTTPS='true', DJANGO_ALLOWED_HOSTS='auction.example.com',
            DJANGO_SECRET_KEY='test-only-' + 'x' * 60, DJANGO_HSTS_SECONDS='31536000',
        )
        result = run_manage('check', '--deploy', **env)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        # Only the two opt-in, domain-wide HSTS choices may remain.
        warnings = set(re.findall(r'\(security\.\w+\)', result.stdout + result.stderr))
        self.assertLessEqual(warnings, {'(security.W005)', '(security.W021)'})
        result = run_manage('check', '--deploy', '--fail-level', 'WARNING', **env,
                            DJANGO_HSTS_INCLUDE_SUBDOMAINS='true', DJANGO_HSTS_PRELOAD='true')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


# --- Phase 9: presentation demo data ----------------------------------------

from django.core.management.base import CommandError


@override_settings(MEDIA_ROOT=TEST_MEDIA)
class SeedDemoTests(TestCase):
    def seed(self, *args):
        out = StringIO()
        call_command('seed_demo', *args, stdout=out)
        return out.getvalue()

    def test_creates_accounts_listings_and_every_state(self):
        output = self.seed('--password', 'Demo-Pass-2026')
        demo_users = User.objects.filter(username__startswith='demo_')
        self.assertEqual(demo_users.count(), 6)
        self.assertTrue(all(user.check_password('Demo-Pass-2026') for user in demo_users))
        self.assertEqual(User.objects.get(username='demo_admin').role, User.Role.ADMIN)
        self.assertNotIn('Demo-Pass-2026', output)  # a chosen password is not echoed

        items = AuctionItem.objects.all()
        self.assertEqual(items.count(), 8)
        self.assertTrue(all(item.images.count() == 2 for item in items))
        displayed = {item.display_status for item in items}
        self.assertTrue({'active', 'scheduled', 'closed', 'no_winner'} <= displayed)
        closed = items.get(status=AuctionItem.Status.CLOSED)
        self.assertEqual((closed.winner.username, closed.final_price), ('demo_buyer2', Decimal('90.00')))
        self.assertTrue(Notification.objects.filter(kind=Notification.Kind.REPORT, user__username='demo_admin').exists())
        self.assertEqual(Watchlist.objects.count(), 2)

    def test_demo_bids_follow_the_increment_rule(self):
        self.seed('--password', 'x')
        for item in AuctionItem.objects.all():
            previous = item.starting_price
            for bid in item.bids.order_by('timestamp'):
                self.assertGreaterEqual(bid.amount, previous + item.min_increment, item.title)
                self.assertLessEqual(bid.timestamp, timezone.now())
                previous = bid.amount

    def test_random_password_is_printed_once(self):
        output = self.seed()
        self.assertIn('Password:', output)
        password = output.split('Password:')[1].split()[0]
        self.assertTrue(User.objects.get(username='demo_buyer1').check_password(password))

    def test_refuses_to_duplicate_then_reset_and_remove_only_demo_data(self):
        real_seller = make_user('real_seller', role=User.Role.SELLER)
        real_item = AuctionItem.objects.create(
            seller=real_seller, category=Category.objects.get(name='Books'), title='Real listing', description='x',
            starting_price=Decimal('10'), min_increment=Decimal('1'), start_time=timezone.now(),
            end_time=timezone.now() + timedelta(days=1), status=AuctionItem.Status.ACTIVE,
        )
        self.seed('--password', 'x')
        Bid.objects.create(item=real_item, bidder=User.objects.get(username='demo_buyer1'), amount=Decimal('11'))
        with self.assertRaises(CommandError):
            self.seed('--password', 'x')
        self.seed('--reset', '--password', 'y')
        self.assertEqual(AuctionItem.objects.filter(seller__username__startswith='demo_').count(), 8)
        self.seed('--remove')
        self.assertFalse(User.objects.filter(username__startswith='demo_').exists())
        self.assertEqual(list(AuctionItem.objects.values_list('title', flat=True)), ['Real listing'])
        self.assertTrue(User.objects.filter(username='real_seller').exists())


# --- UI redesign: navigation, settings, JSON actions, admin search, bug fixes -----

from .templatetags.money import countdown, format_when


class RoleRedirectTests(BiddingTestBase):
    def test_landing_sends_each_role_home(self):
        self.assertEqual(self.client.get(reverse('landing')).status_code, 200)  # visitors see the landing page
        for user, target in ((self.buyer, 'home'), (self.seller, 'dashboard'), (self.admin, 'dashboard')):
            with self.subTest(role=user.role):
                self.client.force_login(user)
                self.assertRedirects(self.client.get(reverse('landing')), reverse(target))

    def test_auction_list_name_and_old_name_point_to_the_same_page(self):
        self.assertEqual(reverse('auction_list'), reverse('home'))
        self.assertEqual(self.client.get(reverse('auction_list')).status_code, 200)


class ShellTests(BiddingTestBase):
    def test_logout_only_on_the_settings_page(self):
        self.client.force_login(self.buyer)
        logout_form = f'action="{reverse("logout")}"'
        for url in (reverse('home'), reverse('dashboard'), reverse('profile'), reverse('results')):
            with self.subTest(url=url):
                self.assertNotContains(self.client.get(url), logout_form)
        settings_page = self.client.get(reverse('settings'))
        self.assertContains(settings_page, logout_form)
        self.assertContains(settings_page, 'Are you sure you want to log out?')

    def test_bell_shows_unread_count(self):
        Notification.objects.create(user=self.buyer, item=self.item, kind=Notification.Kind.OUTBID)
        self.client.force_login(self.buyer)
        response = self.client.get(reverse('home'))
        self.assertContains(response, 'data-bell')
        self.assertContains(response, '<span class="count-badge">1</span>', html=True)

    def test_no_graduation_project_text(self):
        for url in (reverse('home'), reverse('login')):
            self.assertNotContains(self.client.get(url), 'Graduation project')

    def test_category_chips_removed_from_list(self):
        response = self.client.get(reverse('home'))
        self.assertNotContains(response, 'category-chips')
        self.assertContains(response, 'data-icons-from="category-icons"')

    def test_role_navigation(self):
        self.client.force_login(self.seller)
        self.assertContains(self.client.get(reverse('home')), reverse('create_auction'))
        self.client.force_login(self.buyer)
        self.assertNotContains(self.client.get(reverse('home')), reverse('create_auction'))
        self.client.force_login(self.admin)
        response = self.client.get(reverse('dashboard'))
        self.assertContains(response, 'data-tab-link="users"')


class SettingsTests(BiddingTestBase):
    def test_settings_requires_login(self):
        response = self.client.get(reverse('settings'))
        self.assertRedirects(response, f"{reverse('login')}?next={reverse('settings')}")

    def test_currency_saved_with_form_post_and_with_fetch(self):
        self.client.force_login(self.buyer)
        response = self.client.post(reverse('settings'), {'preferred_currency': 'IQD'}, follow=True)
        self.assertContains(response, 'Your preferred currency has been saved.')
        self.buyer.refresh_from_db()
        self.assertEqual(self.buyer.preferred_currency, 'IQD')
        data = self.client.post(reverse('settings'), {'preferred_currency': 'USD'},
                                HTTP_X_REQUESTED_WITH='XMLHttpRequest').json()
        self.assertTrue(data['ok'])
        self.buyer.refresh_from_db()
        self.assertEqual(self.buyer.preferred_currency, 'USD')
        bad = self.client.post(reverse('settings'), {'preferred_currency': 'EUR'}, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self.assertEqual(bad.status_code, 400)

    def test_password_change(self):
        self.client.force_login(self.buyer)
        new = 'N3w-Str0ng-Pass!'
        response = self.client.post(reverse('password_change'), {
            'old_password': PASSWORD, 'new_password1': new, 'new_password2': new,
        }, follow=True)
        self.assertRedirects(response, reverse('settings'))
        self.assertContains(response, 'Your password has been changed.')
        self.buyer.refresh_from_db()
        self.assertTrue(self.buyer.check_password(new))
        self.assertIn('_auth_user_id', self.client.session)  # still logged in

    def test_profile_has_no_logout_to_change_password_note(self):
        self.client.force_login(self.buyer)
        response = self.client.get(reverse('profile'))
        self.assertNotContains(response, 'log out and use')
        self.assertContains(response, reverse('password_change'))


class JsonActionTests(BiddingTestBase):
    AJAX = {'HTTP_X_REQUESTED_WITH': 'XMLHttpRequest'}

    def test_bid_returns_json_with_new_status(self):
        self.client.force_login(self.buyer)
        data = self.client.post(reverse('place_bid', args=[self.item.pk]), {'amount': '105'}, **self.AJAX).json()
        self.assertTrue(data['ok'])
        self.assertEqual(data['status']['highest_bid'], '105.00')
        self.assertTrue(data['status']['you_are_highest'])
        low = self.client.post(reverse('place_bid', args=[self.item.pk]), {'amount': '106'}, **self.AJAX)
        self.assertEqual(low.status_code, 400)
        self.assertIn('$110.00', low.json()['message'])

    def test_watch_toggle_json(self):
        self.client.force_login(self.buyer)
        url = reverse('toggle_watchlist', args=[self.item.pk])
        self.assertTrue(self.client.post(url, **self.AJAX).json()['watching'])
        self.assertFalse(self.client.post(url, **self.AJAX).json()['watching'])

    def test_report_and_mark_read_json(self):
        self.client.force_login(self.buyer)
        data = self.client.post(reverse('report_listing', args=[self.item.pk]), {'reason': 'Fake'}, **self.AJAX).json()
        self.assertTrue(data['ok'])
        self.client.force_login(self.admin)
        self.assertTrue(self.client.post(reverse('mark_notifications_read'), **self.AJAX).json()['ok'])
        self.assertFalse(Notification.objects.filter(user=self.admin, is_read=False).exists())

    def test_admin_actions_json(self):
        self.client.force_login(self.admin)
        data = self.client.post(reverse('toggle_user', args=[self.buyer.pk]), **self.AJAX).json()
        self.assertEqual((data['ok'], data['is_active']), (True, False))
        data = self.client.post(reverse('update_exchange_rate'), {'rate': '1450'}, **self.AJAX).json()
        self.assertEqual(data['rate'], '1450')
        self.assertTrue(self.client.post(reverse('remove_listing', args=[self.item.pk]), **self.AJAX).json()['ok'])


class AdminSearchTests(BiddingTestBase):
    def setUp(self):
        super().setUp()
        self.disabled = make_user('zed_disabled', is_active=False, first_name='Zed')
        Bid.objects.create(item=self.item, bidder=self.buyer, amount=Decimal('105.00'))
        Bid.objects.create(item=self.item, bidder=self.buyer, amount=Decimal('110.00'))
        self.client.force_login(self.admin)

    def search(self, **params):
        return self.client.get(reverse('admin_users'), params).json()

    def usernames(self, data):
        if 'admin-table' not in data['html']:
            return []  # empty state
        return re.findall(r'<b>([a-z_0-9]+)</b>', data['html'].split('admin-table')[1])

    def test_staff_only(self):
        for user in (self.buyer, self.seller):
            self.client.force_login(user)
            self.assertEqual(self.client.get(reverse('admin_users')).status_code, 403)
            self.assertEqual(self.client.get(reverse('admin_listings')).status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get(reverse('admin_users')).status_code, 302)

    def test_search_fields_and_filters(self):
        self.assertEqual(self.usernames(self.search(q='zed')), ['zed_disabled'])            # username / first name
        self.assertEqual(self.usernames(self.search(q='buyer2@')), ['buyer2'])              # email
        self.assertEqual(set(self.usernames(self.search(role='seller'))), {'seller', 'seller_b'})
        self.assertEqual(self.usernames(self.search(status='disabled')), ['zed_disabled'])
        self.assertEqual(self.usernames(self.search(role='buyer', status='disabled', q='zed')), ['zed_disabled'])
        self.assertEqual(self.usernames(self.search(role='admin', q='zed')), [])
        data = self.search(q='buyer')
        self.assertEqual((data['counts']['all'], data['counts']['buyer'], data['counts']['seller']), (2, 2, 0))

    def test_sorting(self):
        self.assertEqual(self.usernames(self.search(sort='bids'))[0], 'buyer')
        self.assertEqual(self.usernames(self.search(sort='listings'))[0], 'seller')
        names = self.usernames(self.search(sort='name'))
        self.assertEqual(names, sorted(names))

    def test_pagination_twenty_per_page(self):
        for i in range(25):
            make_user(f'bulk{i:02d}')
        first, second = self.search(q='bulk'), self.search(q='bulk', page=2)
        self.assertEqual((first['total'], first['num_pages'], first['has_next']), (25, 2, True))
        self.assertEqual(len(self.usernames(first)), 20)
        self.assertEqual(len(self.usernames(second)), 5)

    def test_listing_search(self):
        other = self.make_item(title='Old radio', seller=self.other_seller, category=Category.objects.get(name='Books'))
        get = lambda **p: self.client.get(reverse('admin_listings'), p).json()
        self.assertEqual(get(lq='radio')['total'], 1)
        self.assertEqual(get(lq='seller_b')['total'], 1)
        self.assertEqual(get(category=other.category_id)['total'], 1)
        self.assertEqual(get(lstatus='live')['total'], 2)
        AuctionItem.objects.filter(pk=other.pk).update(status=AuctionItem.Status.REMOVED)
        self.assertEqual(get(lstatus='removed')['total'], 1)


class BugFixTests(BiddingTestBase):
    def test_countdown_units_are_isolated(self):  # bug 1
        html = str(countdown(timezone.now() + timedelta(days=2, hours=23, minutes=59)))
        self.assertEqual(html.count('<bdi class="cd-unit">'), 3)
        with translation.override('ar'):
            html = str(countdown(timezone.now() + timedelta(days=2, hours=5)))
        self.assertIn('<b>2</b> ي', html)

    def test_bid_controls_only_on_live_auctions_you_may_bid_on(self):  # bug 2
        upcoming = self.make_item(title='Soon', status=AuctionItem.Status.SCHEDULED,
                                  start_time=self.now + timedelta(days=1), end_time=self.now + timedelta(days=2))
        self.client.force_login(self.buyer)
        page = self.client.get(reverse('item_detail', args=[upcoming.pk]))
        self.assertNotContains(page, reverse('place_bid', args=[upcoming.pk]))
        self.assertContains(page, 'Starts in')
        self.assertContains(page, reverse('toggle_watchlist', args=[upcoming.pk]))
        self.assertNotContains(self.client.get(reverse('home')), 'Place bid')  # cards have no bid button
        self.client.force_login(self.seller)
        self.assertNotContains(self.client.get(reverse('item_detail', args=[self.item.pk])), reverse('place_bid', args=[self.item.pk]))

    def test_dates_on_one_line_in_both_languages(self):  # bug 5
        moment = timezone.make_aware(datetime(2026, 10, 31, 23, 28))
        with translation.override('en'):
            self.assertEqual(format_when(moment), 'Oct 31, 2026 · 11:28 PM')
        with translation.override('ar'):
            self.assertEqual(format_when(moment), '31 أكتوبر 2026 · 11:28 م')

    def test_just_now_for_new_notifications(self):  # bug 8
        Notification.objects.create(user=self.buyer, item=self.item, kind=Notification.Kind.OUTBID)
        self.client.force_login(self.buyer)
        self.assertContains(self.client.get(reverse('dashboard')), 'Just now')

    def test_report_is_a_sheet_not_details(self):  # bug 10
        self.client.force_login(self.buyer)
        page = self.client.get(reverse('item_detail', args=[self.item.pk]))
        self.assertNotContains(page, '<details')
        self.assertContains(page, 'id="report-sheet"')

    def test_starting_price_shown_once(self):  # bug 12
        page = self.client.get(reverse('item_detail', args=[self.item.pk])).content.decode()
        self.assertEqual(page.count('>Starting price<'), 1)

    def test_upload_and_wizard_markup(self):  # bug 4 + section 5
        self.client.force_login(self.seller)
        page = self.client.get(reverse('create_auction'))
        self.assertContains(page, 'data-uploader')
        self.assertContains(page, 'data-wizard')
        self.assertContains(page, 'data-validate="photos"')


class DjangoAdminLinkTests(BiddingTestBase):
    def test_only_admins_get_the_django_admin_link(self):
        admin_url = f'href="{reverse("admin:index")}"'
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(reverse('dashboard')), admin_url)   # sidebar
        self.assertContains(self.client.get(reverse('profile')), admin_url, count=2)  # sidebar + profile row (phones)
        for user in (self.buyer, self.seller):
            self.client.force_login(user)
            self.assertNotContains(self.client.get(reverse('profile')), admin_url)


# --- Contact phone number --------------------------------------------------------

class PhoneNumberTests(BiddingTestBase):
    def setUp(self):
        super().setUp()
        User.objects.filter(pk=self.buyer.pk).update(phone='07701234567')
        User.objects.filter(pk=self.buyer2.pk).update(phone='07809998877')
        User.objects.filter(pk=self.seller.pk).update(phone='07505556666')

    def close_with_winner(self):
        Bid.objects.create(item=self.item, bidder=self.buyer, amount=Decimal('105.00'))
        AuctionItem.objects.filter(pk=self.item.pk).update(end_time=timezone.now() - timedelta(seconds=1))
        call_command('close_auctions', stdout=StringIO())

    def page(self, user):
        self.client.force_login(user)
        return self.client.get(reverse('item_detail', args=[self.item.pk]))

    def test_registration_requires_a_valid_phone(self):
        data = {'username': 'pat', 'email': 'pat@example.com', 'role': 'buyer',
                'password1': PASSWORD, 'password2': PASSWORD}
        self.assertIn('phone', self.client.post(reverse('register'), data).context['form'].errors)
        self.assertIn('phone', self.client.post(reverse('register'), {**data, 'phone': '12ab'}).context['form'].errors)
        self.client.post(reverse('register'), {**data, 'phone': '+964 770-123-0000'})
        self.assertEqual(User.objects.get(username='pat').phone, '+9647701230000')

    def test_profile_phone_required_for_buyers_optional_for_admins(self):
        self.client.force_login(self.buyer)
        response = self.client.post(reverse('profile'), {'email': self.buyer.email, 'phone': '', 'preferred_currency': 'USD'})
        self.assertIn('phone', response.context['form'].errors)
        self.client.force_login(self.admin)
        response = self.client.post(reverse('profile'), {'email': self.admin.email, 'phone': '', 'preferred_currency': 'USD'})
        self.assertRedirects(response, reverse('profile'))

    def test_seller_sees_winner_phone_only_after_closing(self):
        Bid.objects.create(item=self.item, bidder=self.buyer, amount=Decimal('105.00'))
        self.assertNotContains(self.page(self.seller), '07701234567')       # still live
        AuctionItem.objects.filter(pk=self.item.pk).update(end_time=timezone.now() - timedelta(seconds=1))
        call_command('close_auctions', stdout=StringIO())
        self.assertContains(self.page(self.seller), 'href="tel:07701234567"')
        results = self.client.get(reverse('results'))
        self.assertContains(results, '07701234567')

    def test_nobody_else_sees_phone_numbers(self):
        self.close_with_winner()
        for user in (self.buyer, self.buyer2, self.other_seller):
            with self.subTest(user=user.username):
                page = self.page(user).content.decode()
                for phone in ('07701234567', '07809998877', '07505556666'):
                    self.assertNotIn(phone, page)
                self.assertNotIn('07701234567', self.client.get(reverse('results')).content.decode()
                                 if user != self.buyer else '')
        self.client.logout()
        self.assertNotContains(self.client.get(reverse('item_detail', args=[self.item.pk])), '07701234567')
        data = self.client.get(reverse('auction_status', args=[self.item.pk])).content.decode()
        self.assertNotIn('0770', data)

    def test_admin_sees_phone_and_can_search_by_it(self):
        self.client.force_login(self.admin)
        dashboard = self.client.get(reverse('dashboard'))
        self.assertContains(dashboard, 'data-phone="07701234567"')
        data = self.client.get(reverse('admin_users'), {'q': '0780 999'}).json()
        self.assertIn('>buyer2<', data['html'])
        self.assertNotIn('>buyer<', data['html'])
        self.assertContains(self.page(self.admin), 'Seller')  # admin item page still renders



class NoLeakedTemplateCommentTests(BiddingTestBase):
    def test_pages_show_no_template_comment_text(self):
        pages = [reverse('home'), reverse('item_detail', args=[self.item.pk]), reverse('login'), reverse('register')]
        for user, urls in ((self.buyer, [reverse('dashboard'), reverse('settings'), reverse('profile'), reverse('results')]),
                           (self.seller, [reverse('dashboard'), reverse('create_auction')]),
                           (self.admin, [reverse('dashboard')])):
            self.client.force_login(user)
            for url in urls:
                with self.subTest(user=user.username, url=url):
                    self.assertNotContains(self.client.get(url), '{#')
        self.client.logout()
        for url in pages:
            with self.subTest(url=url):
                self.assertNotContains(self.client.get(url), '{#')
