from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal

from django.contrib.auth.models import AbstractUser, UserManager as DjangoUserManager
from django.db import models
from django.db.models import F, Max, Q
from django.utils import timezone
from django.utils.translation import get_language, gettext
from django.utils.translation import gettext_lazy as _

CENT = Decimal('0.01')


class Currency(models.TextChoices):
    USD = 'USD', _('US dollar (USD)')
    IQD = 'IQD', _('Iraqi dinar (IQD)')


class UserManager(DjangoUserManager):
    def create_superuser(self, username, email=None, password=None, **extra_fields):
        extra_fields.setdefault('role', User.Role.ADMIN)
        return super().create_superuser(username, email, password, **extra_fields)


class User(AbstractUser):
    class Role(models.TextChoices):
        BUYER = 'buyer', _('Buyer')
        SELLER = 'seller', _('Seller')
        ADMIN = 'admin', _('Administrator')

    email = models.EmailField(_('email address'), unique=True)
    role = models.CharField(_('role'), max_length=10, choices=Role.choices, default=Role.BUYER)
    preferred_currency = models.CharField(
        _('preferred currency'), max_length=3, choices=Currency.choices, default=Currency.USD
    )
    # Contact number for buyers and sellers. Only administrators see it, and the seller of an
    # auction sees the winner's number once the auction has closed.
    phone = models.CharField(_('phone number'), max_length=20, blank=True)

    objects = UserManager()

    def save(self, *args, **kwargs):
        # The role is the single source of truth: administrators get full
        # access to Django admin, every other role gets none.
        is_admin = self.role == self.Role.ADMIN
        self.is_staff = is_admin
        self.is_superuser = is_admin
        super().save(*args, **kwargs)

    @property
    def is_buyer(self):
        return self.role == self.Role.BUYER

    @property
    def is_seller(self):
        return self.role == self.Role.SELLER

    @property
    def is_admin(self):
        return self.role == self.Role.ADMIN


class Category(models.Model):
    name = models.CharField(_('name (English)'), max_length=100, unique=True)
    name_ar = models.CharField(_('name (Arabic)'), max_length=100, unique=True)
    description = models.TextField(_('description'), blank=True)

    class Meta:
        ordering = ['name']
        verbose_name = _('category')
        verbose_name_plural = _('categories')

    def __str__(self):
        return self.display_name

    @property
    def display_name(self):
        return self.name_ar if get_language() == 'ar' else self.name


class AuctionItem(models.Model):
    class Status(models.TextChoices):
        SCHEDULED = 'scheduled', _('Scheduled')
        ACTIVE = 'active', _('Active')
        CLOSED = 'closed', _('Closed')
        NO_WINNER = 'no_winner', _('No winner')
        REMOVED = 'removed', _('Removed')

    seller = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name='listings', verbose_name=_('seller')
    )
    category = models.ForeignKey(
        Category, on_delete=models.PROTECT, related_name='items', verbose_name=_('category')
    )
    title = models.CharField(_('title'), max_length=200)
    description = models.TextField(_('description'))
    starting_price = models.DecimalField(_('starting price (USD)'), max_digits=12, decimal_places=2)
    min_increment = models.DecimalField(_('minimum bid increment (USD)'), max_digits=12, decimal_places=2)
    start_time = models.DateTimeField(_('start time'))
    end_time = models.DateTimeField(_('end time'))
    status = models.CharField(_('status'), max_length=10, choices=Status.choices, default=Status.SCHEDULED)
    winner = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='won_items',
        verbose_name=_('winner'),
    )
    final_price = models.DecimalField(
        _('final price (USD)'), max_digits=12, decimal_places=2, null=True, blank=True
    )
    created_at = models.DateTimeField(_('created at'), auto_now_add=True)

    class Meta:
        ordering = ['end_time']
        verbose_name = _('auction item')
        verbose_name_plural = _('auction items')
        indexes = [models.Index(fields=['status', 'end_time'])]
        constraints = [
            models.CheckConstraint(condition=Q(starting_price__gt=0), name='item_starting_price_positive'),
            models.CheckConstraint(condition=Q(min_increment__gt=0), name='item_min_increment_positive'),
            models.CheckConstraint(condition=Q(end_time__gt=F('start_time')), name='item_end_after_start'),
        ]

    def __str__(self):
        return self.title

    # Status by the clock. Bids and pages use these, so they stay correct in the
    # gap before close_auctions next runs.
    @property
    def is_live_status(self):
        return self.status in (self.Status.SCHEDULED, self.Status.ACTIVE)

    @property
    def has_started(self):
        return timezone.now() >= self.start_time

    @property
    def has_ended(self):
        return timezone.now() >= self.end_time

    @property
    def is_open(self):
        return self.is_live_status and self.has_started and not self.has_ended

    @property
    def display_status(self):
        """'scheduled', 'active', 'ending' (ended, result pending) or the stored final status."""
        if not self.is_live_status:
            return self.status
        if self.has_ended:
            return 'ending'
        return self.Status.ACTIVE if self.has_started else self.Status.SCHEDULED

    def highest_bid_amount(self):
        return self.bids.aggregate(m=Max('amount'))['m']

    @property
    def cover_image(self):
        images = list(self.images.all())
        return images[0] if images else None


class ItemImage(models.Model):
    item = models.ForeignKey(
        AuctionItem, on_delete=models.CASCADE, related_name='images', verbose_name=_('auction item')
    )
    image = models.ImageField(_('image'), upload_to='auction_items/')
    uploaded_at = models.DateTimeField(_('uploaded at'), auto_now_add=True)

    class Meta:
        ordering = ['uploaded_at']
        verbose_name = _('item image')
        verbose_name_plural = _('item images')

    def __str__(self):
        return self.image.name


class Bid(models.Model):
    item = models.ForeignKey(
        AuctionItem, on_delete=models.PROTECT, related_name='bids', verbose_name=_('auction item')
    )
    bidder = models.ForeignKey(User, on_delete=models.PROTECT, related_name='bids', verbose_name=_('bidder'))
    amount = models.DecimalField(_('amount (USD)'), max_digits=12, decimal_places=2)
    timestamp = models.DateTimeField(_('time'), auto_now_add=True)

    class Meta:
        ordering = ['-amount', 'timestamp']
        verbose_name = _('bid')
        verbose_name_plural = _('bids')
        indexes = [models.Index(fields=['item', '-amount'])]

    def __str__(self):
        return f'{self.item} — {self.amount} USD'


class Watchlist(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='watchlist', verbose_name=_('user'))
    item = models.ForeignKey(
        AuctionItem, on_delete=models.CASCADE, related_name='watchers', verbose_name=_('auction item')
    )
    date_added = models.DateTimeField(_('date added'), auto_now_add=True)

    class Meta:
        unique_together = ('user', 'item')
        ordering = ['-date_added']
        verbose_name = _('watchlist entry')
        verbose_name_plural = _('watchlist entries')

    def __str__(self):
        return f'{self.user} → {self.item}'


class Notification(models.Model):
    class Kind(models.TextChoices):
        OUTBID = 'outbid', _('Outbid')
        NEW_BID = 'new_bid', _('New bid')
        WON = 'won', _('Won')
        SOLD = 'sold', _('Sold')
        NO_WINNER = 'no_winner', _('No winner')
        REPORT = 'report', _('Listing reported')

    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name='notifications', verbose_name=_('recipient')
    )
    item = models.ForeignKey(
        AuctionItem,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='notifications',
        verbose_name=_('auction item'),
    )
    kind = models.CharField(_('kind'), max_length=10, choices=Kind.choices)
    message = models.TextField(_('message'), blank=True)
    timestamp = models.DateTimeField(_('time'), auto_now_add=True)
    is_read = models.BooleanField(_('read'), default=False)

    class Meta:
        ordering = ['-timestamp']
        verbose_name = _('notification')
        verbose_name_plural = _('notifications')

    def __str__(self):
        return f'{self.get_kind_display()} → {self.user}'

    def text(self):
        """The sentence shown to the reader, built in the active language at display time."""
        templates = {
            self.Kind.OUTBID: gettext('You were outbid on “%(item)s”.'),
            self.Kind.NEW_BID: gettext('New bid on your listing “%(item)s”.'),
            self.Kind.WON: gettext('You won the auction for “%(item)s”.'),
            self.Kind.SOLD: gettext('Your listing “%(item)s” has been sold.'),
            self.Kind.NO_WINNER: gettext('Your listing “%(item)s” ended with no bids.'),
            self.Kind.REPORT: gettext('The listing “%(item)s” was reported.'),
        }
        return templates[self.kind] % {'item': self.item.title if self.item else '—'}


class ExchangeRate(models.Model):
    """Units of `currency` per 1 USD. USD itself is the base and is never stored."""

    currency = models.CharField(
        _('currency'),
        max_length=3,
        choices=[(Currency.IQD.value, Currency.IQD.label)],
        unique=True,
    )
    rate = models.DecimalField(_('rate per 1 USD'), max_digits=12, decimal_places=4)
    updated_at = models.DateTimeField(_('updated at'), auto_now=True)
    updated_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='+',
        verbose_name=_('updated by'),
    )

    class Meta:
        verbose_name = _('exchange rate')
        verbose_name_plural = _('exchange rates')
        constraints = [models.CheckConstraint(condition=Q(rate__gt=0), name='exchange_rate_positive')]

    def __str__(self):
        return f'1 USD = {self.rate} {self.currency}'

    @classmethod
    def rate_for(cls, currency):
        if currency == Currency.USD:
            return Decimal('1')
        return cls.objects.get(currency=currency).rate

    @staticmethod
    def to_usd(amount, currency, rate):
        """Amount typed in `currency` → USD, rounded to the nearest cent."""
        if currency == Currency.USD:
            return Decimal(amount).quantize(CENT, ROUND_HALF_UP)
        return (Decimal(amount) / rate).quantize(CENT, ROUND_HALF_UP)

    @staticmethod
    def from_usd(amount_usd, currency, rate, round_up=False):
        """USD → `currency`. IQD uses whole dinars; round_up makes a shown minimum always pass."""
        if currency == Currency.USD:
            return Decimal(amount_usd).quantize(CENT, ROUND_HALF_UP)
        value = Decimal(amount_usd) * rate
        return value.quantize(Decimal('1'), ROUND_CEILING if round_up else ROUND_HALF_UP)
