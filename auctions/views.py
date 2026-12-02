from datetime import datetime
from decimal import Decimal
from functools import wraps

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Case, Count, F, IntegerField, Max, Q, Sum, Value, When
from django.db.models.functions import Coalesce, TruncMonth
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import formats, timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.utils.translation import ngettext
from django.views.decorators.http import require_GET, require_POST

from django.template.loader import render_to_string

from .forms import (
    AuctionItemForm, BidForm, CurrencyForm, ExchangeRateForm, ProfileForm, RegisterForm, ReportForm, SearchForm,
)
from .models import AuctionItem, Bid, Category, Currency, ExchangeRate, Notification, User, Watchlist
from .templatetags.money import format_money, format_when

ITEMS_PER_PAGE = 12
BIDS_SHOWN = 20
ADMIN_PAGE_SIZE = 20


def wants_json(request):
    """True for fetch() calls from static/js; plain form posts still get redirects."""
    return request.headers.get('x-requested-with') == 'XMLHttpRequest'


def reply(request, ok, message, redirect_to, **data):
    """Answer an action with JSON for fetch() callers, or a toast message + redirect otherwise."""
    if wants_json(request):
        return JsonResponse({'ok': ok, 'message': message, **data}, status=200 if ok else 400)
    (messages.success if ok else messages.error)(request, message)
    return redirect(redirect_to)


def nav_context(request):
    """Context processor: what the sidebar, tab bar and bell need on every page."""
    match = getattr(request, 'resolver_match', None)
    context = {'nav_page': match.url_name if match else ''}
    user = getattr(request, 'user', None)
    if not user or not user.is_authenticated:
        return context
    name = user.get_full_name() or user.username
    context.update({
        'nav_unread': user.notifications.filter(is_read=False).count(),
        'nav_initials': ''.join(part[0] for part in name.split()[:2]).upper() or user.username[:1].upper(),
        'nav_name': user.first_name or user.username,
    })
    if user.role == User.Role.ADMIN:
        context['nav_reports'] = user.notifications.filter(kind=Notification.Kind.REPORT, is_read=False).count()
    return context


# --- Role checks -----------------------------------------------------------
# Guests are sent to the login page; logged-in users with the wrong role get 403.

def role_required(*roles):
    def decorator(view_func):
        @wraps(view_func)
        @login_required
        def wrapper(request, *args, **kwargs):
            if request.user.role not in roles:
                raise PermissionDenied
            return view_func(request, *args, **kwargs)

        return wrapper

    return decorator


seller_required = role_required(User.Role.SELLER)
admin_required = role_required(User.Role.ADMIN)
# Buyers and sellers may bid (owner decision 3); administrators may not.
bidder_required = role_required(User.Role.BUYER, User.Role.SELLER)


def viewer_currency(request):
    return request.user.preferred_currency if request.user.is_authenticated else Currency.USD


def safe_next(request, default):
    """The POSTed 'next' URL if it points back to this site, otherwise `default`."""
    target = request.POST.get('next', '')
    if url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return target
    return default


def status_for_start(start_time):
    return AuctionItem.Status.ACTIVE if start_time <= timezone.now() else AuctionItem.Status.SCHEDULED


def status_badge(item):
    """(label, css class) for item.display_status."""
    return {
        'active': (_('Live'), 'status-active'),
        'scheduled': (_('Upcoming'), 'status-scheduled'),
        'ending': (_('Ended — result pending'), 'status-ending'),
        AuctionItem.Status.CLOSED: (_('Closed'), 'status-closed'),
        AuctionItem.Status.NO_WINNER: (_('Ended with no winner'), 'status-closed'),
        AuctionItem.Status.REMOVED: (_('Removed by an administrator'), 'status-removed'),
    }[item.display_status]


def mask_username(name):
    """Bidders are shown as a***e so buyers stay anonymous to each other."""
    return name[0] + '*' if len(name) <= 2 else f'{name[0]}***{name[-1]}'


def bid_snapshot(request, item):
    """Everything the item page shows about bidding; shared by the page and the polling endpoint."""
    currency = viewer_currency(request)
    rate = ExchangeRate.rate_for(currency)
    bids = list(item.bids.select_related('bidder')[:BIDS_SHOWN])  # ordered by -amount
    bid_count = item.bids.count()
    highest = bids[0] if bids else None
    current = highest.amount if highest else item.starting_price
    minimum = current + item.min_increment
    user = request.user
    label, css = status_badge(item)

    def bidder_name(bid):
        return _('You') if user.is_authenticated and bid.bidder_id == user.pk else mask_username(bid.bidder.username)

    return {
        'bids': bids,
        'bid_count': bid_count,
        'highest_bid': highest.amount if highest else None,
        'current_price': current,
        'minimum_bid': minimum,
        'minimum_bid_input': ExchangeRate.from_usd(minimum, currency, rate, round_up=True),
        'currency': currency,
        'you_are_highest': bool(highest and user.is_authenticated and highest.bidder_id == user.pk and item.is_live_status),
        'status_label': label,
        'status_css': css,
        'json': {
            'highest_bid': str(highest.amount) if highest else None,
            'highest_bid_display': format_money(ExchangeRate.from_usd(current, currency, rate), currency),
            'price_label': (
                _('Winning bid') if item.status == AuctionItem.Status.CLOSED
                else _('Current highest bid') if highest else _('Starting price')
            ),
            'currency': currency,
            'bid_count': bid_count,
            'bid_count_display': ngettext('%(counter)s bid', '%(counter)s bids', bid_count) % {'counter': bid_count},
            'minimum_bid_display': format_money(
                ExchangeRate.from_usd(minimum, currency, rate, round_up=True), currency
            ),
            'minimum_bid_input': str(ExchangeRate.from_usd(minimum, currency, rate, round_up=True)),
            'status': item.display_status,
            'status_label': label,
            'status_css': css,
            'is_open': item.is_open,
            'you_are_highest': bool(highest and user.is_authenticated and highest.bidder_id == user.pk and item.is_live_status),
            'start_time': item.start_time.isoformat(),
            'end_time': item.end_time.isoformat(),
            'end_ms': int(item.end_time.timestamp() * 1000),
            'can_bid': bool(item.is_open and user.is_authenticated and user.role != User.Role.ADMIN
                            and user.pk != item.seller_id),
            'server_time': timezone.now().isoformat(timespec='milliseconds'),
            'bids': [
                {
                    'bidder': bidder_name(bid),
                    'amount_display': format_money(ExchangeRate.from_usd(bid.amount, currency, rate), currency),
                    'time': format_when(bid.timestamp),
                    'is_you': user.is_authenticated and bid.bidder_id == user.pk,
                }
                for bid in bids
            ],
        },
    }


# --- Pages -----------------------------------------------------------------

# --- Landing page ----------------------------------------------------------
# The first page a new visitor sees. Logged-in users go straight to their area.

CATEGORY_ICONS = {
    'Antiques & collectibles': '<path d="M8 21h8M12 17v4M7 4h10l-1 7a4 4 0 0 1-8 0z"/><path d="M7 6H4a3 3 0 0 0 3 4M17 6h3a3 3 0 0 1-3 4"/>',
    'Books': '<path d="M4 19.5V5a2 2 0 0 1 2-2h13v16H6a2 2 0 0 0-2 2.5z"/><path d="M6 17h13"/>',
    'Electronics': '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>',
    'Fashion': '<path d="M8 3 4 6l2 4 2-1v12h8V9l2 1 2-4-4-3c0 2-2 3-4 3S8 5 8 3z"/>',
    'Furniture': '<path d="M5 11V7a3 3 0 0 1 3-3h8a3 3 0 0 1 3 3v4"/><path d="M3 13a2 2 0 0 1 4 0v2h10v-2a2 2 0 0 1 4 0v4H3z"/><path d="M6 17v3M18 17v3"/>',
    'Vehicles': '<path d="M5 17h14M3 17v-4l2-5a2 2 0 0 1 2-1h10a2 2 0 0 1 2 1l2 5v4"/><circle cx="7.5" cy="17.5" r="1.5"/><circle cx="16.5" cy="17.5" r="1.5"/><path d="M4 12h16"/>',
    'Watches & jewelry': '<circle cx="12" cy="12" r="5"/><path d="M12 10v2l1 1M9 7l1-4h4l1 4M9 17l1 4h4l1-4"/>',
    'Other': '<rect x="3" y="7" width="18" height="13" rx="2"/><path d="M8 7V5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2M3 12h18"/>',
}


def landing(request):
    if request.user.is_authenticated:
        if request.user.role in (User.Role.SELLER, User.Role.ADMIN):
            return redirect('dashboard')
        return redirect('home')

    now = timezone.now()
    open_statuses = (AuctionItem.Status.SCHEDULED, AuctionItem.Status.ACTIVE)
    live = (
        AuctionItem.objects.filter(status__in=open_statuses, start_time__lte=now, end_time__gt=now)
        .select_related('category')
        .prefetch_related('images')
        .annotate(current_price=Coalesce(Max('bids__amount'), F('starting_price')), bid_count=Count('bids'))
        .order_by('end_time')
    )
    categories = list(Category.objects.annotate(
        live_count=Count('items', filter=Q(items__status__in=open_statuses, items__end_time__gt=now))
    ))
    for category in categories:
        category.icon = CATEGORY_ICONS.get(category.name, CATEGORY_ICONS['Other'])
    live_items = list(live[:4])
    return render(request, 'auctions/landing.html', {
        'live_items': live_items,
        'hero_item': live_items[0] if live_items else None,
        'categories': categories,
        'stats': {
            'members': User.objects.filter(is_active=True).exclude(role=User.Role.ADMIN).count(),
            'live': live.count(),
            'bids': Bid.objects.count(),
            'categories': len(categories),
        },
    })


def home(request):
    now = timezone.now()
    items = (
        AuctionItem.objects.filter(
            status__in=(AuctionItem.Status.SCHEDULED, AuctionItem.Status.ACTIVE), end_time__gt=now
        )
        .select_related('category')
        .prefetch_related('images')
        .annotate(
            current_price=Coalesce(Max('bids__amount'), F('starting_price')),
            bid_count=Count('bids'),
            not_started=Case(When(start_time__gt=now, then=Value(1)), default=Value(0), output_field=IntegerField()),
        )
        # Live auctions ending soonest first, then upcoming ones.
        .order_by('not_started', 'end_time', 'start_time')
    )

    form = SearchForm(request.GET or None)
    if form.is_valid():
        data = form.cleaned_data
        currency = viewer_currency(request)
        rate = ExchangeRate.rate_for(currency)
        if data['q']:
            items = items.filter(Q(title__icontains=data['q']) | Q(description__icontains=data['q']))
        if data['category']:
            items = items.filter(category=data['category'])
        if data['min_price'] is not None:
            items = items.filter(current_price__gte=ExchangeRate.to_usd(data['min_price'], currency, rate))
        if data['max_price'] is not None:
            items = items.filter(current_price__lte=ExchangeRate.to_usd(data['max_price'], currency, rate))

    page = Paginator(items, ITEMS_PER_PAGE).get_page(request.GET.get('page'))
    params = request.GET.copy()
    params.pop('page', None)
    # Active filters as removable pills: (label, querystring without that filter).
    active_filters = []
    if form.is_valid():
        data = form.cleaned_data
        currency = viewer_currency(request)
        for key, label in (
            ('q', data['q'] and f'“{data["q"]}”'),
            ('category', data['category'] and data['category'].display_name),
            ('min_price', data['min_price'] is not None and _('From %(amount)s') % {
                'amount': format_money(data['min_price'], currency)}),
            ('max_price', data['max_price'] is not None and _('Up to %(amount)s') % {
                'amount': format_money(data['max_price'], currency)}),
        ):
            if label:
                rest = params.copy()
                rest.pop(key, None)
                active_filters.append((label, rest.urlencode()))
    watched = set()
    if request.user.is_authenticated:
        watched = set(Watchlist.objects.filter(user=request.user).values_list('item_id', flat=True))
    return render(request, 'auctions/home.html', {
        'form': form,
        'page': page,
        'querystring': params.urlencode(),
        'is_filtered': bool(params),
        'active_filters': active_filters,
        'watched_ids': watched,
        'category_icons': category_icon_map(),
    })


def category_icon_map():
    """{category pk: svg path data} for the themed category select."""
    return {str(c.pk): CATEGORY_ICONS.get(c.name, CATEGORY_ICONS['Other']) for c in Category.objects.all()}


def item_detail(request, pk):
    item = get_object_or_404(
        AuctionItem.objects.select_related('seller', 'category', 'winner').prefetch_related('images'), pk=pk
    )
    user = request.user
    is_owner = user.is_authenticated and user.pk == item.seller_id
    if item.status == AuctionItem.Status.REMOVED and not (is_owner or (user.is_authenticated and user.is_admin)):
        raise Http404
    snapshot = bid_snapshot(request, item)
    bid_form = BidForm(currency=snapshot['currency'], initial={'amount': snapshot['minimum_bid_input']})
    return render(request, 'auctions/item_detail.html', {
        **snapshot,
        'item': item,
        'is_owner': is_owner,
        'can_edit': is_owner and item.is_live_status and not item.has_ended,
        'bid_form': bid_form,
        'winner_name': winner_display_name(item, user),
        'you_won': user.is_authenticated and item.winner_id == user.pk,
        'winner_phone': (
            item.winner.phone if item.status == AuctionItem.Status.CLOSED and item.winner_id
            and user.is_authenticated and (is_owner or user.is_admin) else ''
        ),
        'is_watching': user.is_authenticated and Watchlist.objects.filter(user=user, item=item).exists(),
        'report_form': ReportForm(),
        # Bid controls only on live auctions this user may bid on (bug 2).
        'can_bid': snapshot['json']['can_bid'],
        # +/- stepper step: the minimum increment in the viewer's currency.
        'increment_input': ExchangeRate.from_usd(
            item.min_increment, snapshot['currency'], ExchangeRate.rate_for(snapshot['currency']), round_up=True
        ),
        'category_icon': CATEGORY_ICONS.get(item.category.name, CATEGORY_ICONS['Other']),
    })


def winner_display_name(item, user):
    """The seller, the winner and admins see the winner's username; everyone else sees it masked."""
    if not item.winner_id:
        return ''
    if user.is_authenticated and (user.pk in (item.winner_id, item.seller_id) or user.is_admin):
        return item.winner.username
    return mask_username(item.winner.username)


def ended_auctions():
    """Closed auctions plus ones past their end time that close_auctions has not processed yet."""
    return AuctionItem.objects.filter(
        Q(status__in=(AuctionItem.Status.CLOSED, AuctionItem.Status.NO_WINNER))
        | Q(status__in=(AuctionItem.Status.SCHEDULED, AuctionItem.Status.ACTIVE), end_time__lte=timezone.now())
    ).select_related('winner', 'seller').order_by('-end_time')


@login_required
def results(request):
    user = request.user
    context = {}
    if user.is_admin:
        context['all_page'] = Paginator(ended_auctions(), ITEMS_PER_PAGE * 2).get_page(request.GET.get('page'))
        context['all_rows'] = [(item, winner_display_name(item, user)) for item in context['all_page']]
    else:
        # Filtering on bids__bidder before annotating makes Max() cover only this user's bids.
        bid_on = ended_auctions().filter(bids__bidder=user).annotate(my_top=Max('bids__amount'))
        context['bid_page'] = Paginator(bid_on, ITEMS_PER_PAGE * 2).get_page(request.GET.get('page'))
        context['bid_rows'] = [(item, winner_display_name(item, user)) for item in context['bid_page']]
        if user.is_seller:
            sold = ended_auctions().filter(seller=user)
            context['sales_page'] = Paginator(sold, ITEMS_PER_PAGE * 2).get_page(request.GET.get('spage'))
    return render(request, 'auctions/results.html', context)


@require_POST
@bidder_required
def place_bid(request, pk):
    """Bidding engine (PROJECT_PLAN.md §8.3). Rule: B_new ≥ B_current + ΔB, checked under a row lock."""
    user = request.user  # step 1: authenticated buyer or seller (bidder_required)
    form = BidForm(request.POST, currency=user.preferred_currency)
    item_url = reverse('item_detail', args=[pk]) + '#bid'
    if not form.is_valid():
        return reply(request, False, ' '.join(form.errors.get('amount', [])), item_url)
    amount = form.cleaned_data['amount']  # USD

    error = None
    with transaction.atomic():
        # Step 2: lock the auction row so concurrent bids are validated one at a time.
        item = get_object_or_404(AuctionItem.objects.select_for_update(), pk=pk)
        now = timezone.now()
        # Step 3: the auction has started and has not ended (checked here, not only by close_auctions).
        if not item.is_live_status:
            error = _('This auction is closed and no longer accepts bids.')
        elif now < item.start_time:
            error = _('This auction has not started yet.')
        elif now >= item.end_time:
            error = _('This auction has ended. Bids are no longer accepted.')
        # Step 4: the seller cannot bid on their own item.
        elif item.seller_id == user.pk:
            error = _('You cannot bid on your own item.')
        else:
            # Step 5: current highest bid, or the starting price when there are none.
            previous = item.bids.order_by('-amount', 'timestamp').first()
            current = previous.amount if previous else item.starting_price
            minimum = current + item.min_increment
            # Step 6: B_new ≥ B_current + ΔB.
            if amount < minimum:
                shown = ExchangeRate.from_usd(minimum, form.currency, form.rate, round_up=True)
                error = _('Your bid is too low. The minimum bid is %(minimum)s.') % {
                    'minimum': format_money(shown, form.currency)
                }
            else:
                # Step 7: save the accepted bid.
                Bid.objects.create(item=item, bidder=user, amount=amount)
                if item.status == AuctionItem.Status.SCHEDULED:
                    item.status = AuctionItem.Status.ACTIVE
                    item.save(update_fields=['status'])
                # Step 9: notify interested users once the bid is committed.
                outbid_user_id = previous.bidder_id if previous and previous.bidder_id != user.pk else None
                transaction.on_commit(lambda: notify_new_bid(item, outbid_user_id))

    # Step 8: the item page shows the new highest bid (and polling updates other viewers).
    message = error or _('Your bid has been placed. You are now the highest bidder.')
    snapshot = bid_snapshot(request, AuctionItem.objects.get(pk=pk))['json'] if wants_json(request) else {}
    return reply(request, not error, message, item_url, status=snapshot)


def notify_new_bid(item, outbid_user_id):
    notes = [Notification(user_id=item.seller_id, item=item, kind=Notification.Kind.NEW_BID)]
    if outbid_user_id:
        notes.append(Notification(user_id=outbid_user_id, item=item, kind=Notification.Kind.OUTBID))
    Notification.objects.bulk_create(notes)


@require_GET
def auction_status(request, pk):
    """Polling endpoint for static/js/auction.js."""
    item = get_object_or_404(AuctionItem.objects.exclude(status=AuctionItem.Status.REMOVED), pk=pk)
    return JsonResponse(bid_snapshot(request, item)['json'])


LIVE_STATUSES = (AuctionItem.Status.SCHEDULED, AuctionItem.Status.ACTIVE)
NOTIFICATIONS_SHOWN = 20
GROWTH_MONTHS = 6


@login_required
def dashboard(request):
    """One page, a section per role (PROJECT_PLAN.md §8.8), shown as segmented tabs."""
    user = request.user
    notifications = user.notifications.select_related('item')
    context = {
        'notifications': notifications[:NOTIFICATIONS_SHOWN],
        'unread_count': notifications.filter(is_read=False).count(),
        'ending_soon': ending_soon_items(),
    }
    if user.is_admin:
        context.update(admin_dashboard_context(request))
    else:
        context.update(bidder_dashboard_context(request))
        if user.is_seller:
            context.update(seller_dashboard_context(request))
    context['section_rows'] = dashboard_sections(user, context)
    context['section_names'] = ['overview'] + [row['id'] for row in context['section_rows']]
    return render(request, 'auctions/dashboard.html', context)


def dashboard_sections(user, ctx):
    """The rows listed on the Overview; each opens its section (#id)."""
    unread = ctx['unread_count']
    notes = {'id': 'notifications', 'icon': 'bell', 'title': _('Notifications'),
             'sub': _('%(n)s unread') % {'n': unread} if unread else _("You're all caught up"), 'badge': unread}
    if user.is_admin:
        stats = ctx['admin_stats']
        return [
            {'id': 'users', 'icon': 'users', 'title': _('Users'),
             'sub': _('%(n)s accounts') % {'n': stats['total']}},
            {'id': 'listings', 'icon': 'layers', 'title': _('Listings'),
             'sub': _('%(n)s live auctions') % {'n': stats['live_auctions']}},
            {'id': 'reports', 'icon': 'flag', 'title': _('Reports'), 'tone': 'danger',
             'sub': _('%(n)s open') % {'n': stats['open_reports']}, 'badge': stats['open_reports']},
            {'id': 'exchange-rate', 'icon': 'coins', 'title': _('Exchange rate'),
             'sub': f"1 USD = {ctx['rate'].rate.normalize():f} IQD"},
            notes,
        ]
    stats = ctx['buyer_stats']
    rows = []
    if user.is_seller:
        rows.append({'id': 'listings', 'icon': 'package', 'title': _('My listings'),
                     'sub': _('%(n)s active') % {'n': ctx['seller_stats']['current_listings']}})
    rows += [
        {'id': 'bids', 'icon': 'tag', 'title': _('My bids'),
         'sub': _('%(n)s bids placed') % {'n': ctx['bids_page'].paginator.count}},
        {'id': 'won', 'icon': 'trophy', 'title': _('Won auctions'), 'tone': 'success',
         'sub': _('%(n)s won') % {'n': stats['won']}},
        {'id': 'watchlist', 'icon': 'heart', 'title': _('Watchlist'),
         'sub': _('%(n)s watched') % {'n': stats['watching']}},
        notes,
    ]
    return rows


def ending_soon_items(limit=8):
    """Live auctions closing first, for the horizontal "ending soon" row."""
    now = timezone.now()
    return list(
        AuctionItem.objects.filter(status__in=LIVE_STATUSES, start_time__lte=now, end_time__gt=now)
        .select_related('category').prefetch_related('images')
        .annotate(current_price=Coalesce(Max('bids__amount'), F('starting_price')), bid_count=Count('bids'))
        .order_by('end_time')[:limit]
    )


def bidder_dashboard_context(request):
    user = request.user
    now = timezone.now()
    my_bids = (
        Bid.objects.filter(bidder=user)
        .select_related('item')
        .annotate(item_top=Max('item__bids__amount'))
        .order_by('-timestamp')
    )
    won = AuctionItem.objects.filter(winner=user, status=AuctionItem.Status.CLOSED).order_by('-end_time')
    lost_count = (
        AuctionItem.objects.filter(status=AuctionItem.Status.CLOSED, bids__bidder=user)
        .exclude(winner=user).distinct().count()
    )
    watchlist = (
        user.watchlist.select_related('item')
        .annotate(current_price=Coalesce(Max('item__bids__amount'), F('item__starting_price')))
    )
    return {
        'bids_page': Paginator(my_bids, BIDS_SHOWN).get_page(request.GET.get('page')),
        'won_items': won[:10],
        'buyer_stats': {
            'active_bids': AuctionItem.objects.filter(
                bids__bidder=user, status__in=LIVE_STATUSES, end_time__gt=now
            ).distinct().count(),
            'won': won.count(),
            'lost': lost_count,
            'watching': watchlist.count(),
        },
        'watchlist': watchlist,
    }


def seller_dashboard_context(request):
    user = request.user
    now = timezone.now()
    listings = (
        AuctionItem.objects.filter(seller=user)
        .annotate(
            bid_count=Count('bids'),
            bidder_count=Count('bids__bidder', distinct=True),
            last_bid=Max('bids__amount'),
        )
        .order_by('-created_at')
    )
    sold = AuctionItem.objects.filter(seller=user, status=AuctionItem.Status.CLOSED)
    return {
        'listings': listings,
        'seller_stats': {
            'total_sales': sold.aggregate(total=Coalesce(Sum('final_price'), Value(Decimal('0'))))['total'],
            'items_sold': sold.count(),
            'current_listings': listings.filter(status__in=LIVE_STATUSES, end_time__gt=now).count(),
        },
    }


def admin_dashboard_context(request):
    now = timezone.now()
    rate = ExchangeRate.objects.select_related('updated_by').get(currency=Currency.IQD)
    reports = request.user.notifications.filter(kind=Notification.Kind.REPORT).select_related('item', 'item__seller')
    user_counts = User.objects.aggregate(
        total=Count('id'),
        buyers=Count('id', filter=Q(role=User.Role.BUYER)),
        sellers=Count('id', filter=Q(role=User.Role.SELLER)),
        disabled=Count('id', filter=Q(is_active=False)),
    )
    return {
        'admin_stats': {
            **user_counts,
            'live_auctions': AuctionItem.objects.filter(
                status__in=LIVE_STATUSES, start_time__lte=now, end_time__gt=now
            ).count(),
            'open_reports': reports.filter(is_read=False).count(),
            'bids': Bid.objects.count(),
            'closed_auctions': AuctionItem.objects.filter(
                status__in=(AuctionItem.Status.CLOSED, AuctionItem.Status.NO_WINNER)
            ).count(),
        },
        # Auctions past their end time that close_auctions has not closed: a sign the scheduler is not running.
        'overdue_count': AuctionItem.objects.filter(status__in=LIVE_STATUSES, end_time__lte=now).count(),
        'user_growth': user_growth(now),
        'users_result': admin_user_search(request.GET),
        'listings_result': admin_listing_search(request.GET),
        'reports': reports[:50],
        'rate': rate,
        'rate_form': ExchangeRateForm(instance=rate),
        'categories': Category.objects.all(),
        'category_icons': category_icon_map(),
    }


USER_SORTS = {
    'newest': '-date_joined',
    'oldest': 'date_joined',
    'name': 'username',
    'bids': '-bid_total',
    'listings': '-listing_total',
}


def admin_user_search(params):
    """Server-side user search for the admin users tab (filters + sort + 20 per page)."""
    q = params.get('q', '').strip()
    role = params.get('role', '')
    status = params.get('status', '')
    sort = params.get('sort', 'newest')
    users = User.objects.annotate(
        bid_total=Count('bids', distinct=True),
        listing_total=Count('listings', distinct=True),
    )
    if q:
        users = users.filter(
            Q(username__icontains=q) | Q(email__icontains=q) | Q(first_name__icontains=q) | Q(last_name__icontains=q)
            | Q(phone__icontains=q.replace(' ', ''))
        )
    # Counts for the quick switch follow the search and status filter, not the role filter.
    if status in ('active', 'disabled'):
        users = users.filter(is_active=(status == 'active'))
    counts = users.aggregate(
        all=Count('id', distinct=True),
        buyer=Count('id', filter=Q(role=User.Role.BUYER), distinct=True),
        seller=Count('id', filter=Q(role=User.Role.SELLER), distinct=True),
    )
    if role in User.Role.values:
        users = users.filter(role=role)
    users = users.order_by(USER_SORTS.get(sort, '-date_joined'), 'username')
    page = Paginator(users, ADMIN_PAGE_SIZE).get_page(params.get('page'))
    return {'page': page, 'counts': counts, 'filters': {'q': q, 'role': role, 'status': status, 'sort': sort}}


LISTING_STATUS_FILTERS = {
    'live': lambda now: Q(status__in=LIVE_STATUSES, start_time__lte=now, end_time__gt=now),
    'upcoming': lambda now: Q(status__in=LIVE_STATUSES, start_time__gt=now),
    'ended': lambda now: Q(status__in=(AuctionItem.Status.CLOSED, AuctionItem.Status.NO_WINNER))
    | Q(status__in=LIVE_STATUSES, end_time__lte=now),
    'removed': lambda now: Q(status=AuctionItem.Status.REMOVED),
}


def admin_listing_search(params):
    """Server-side listing search for the admin listings tab."""
    q = params.get('lq', '').strip()
    category = params.get('category', '')
    status = params.get('lstatus', '')
    listings = (
        AuctionItem.objects.select_related('seller', 'category').prefetch_related('images')
        .annotate(bid_count=Count('bids'),
                  is_live=Case(When(status__in=LIVE_STATUSES, then=Value(0)), default=Value(1),
                               output_field=IntegerField()))
        .order_by('is_live', '-created_at')
    )
    if q:
        listings = listings.filter(Q(title__icontains=q) | Q(seller__username__icontains=q))
    if category.isdigit():
        listings = listings.filter(category_id=category)
    if status in LISTING_STATUS_FILTERS:
        listings = listings.filter(LISTING_STATUS_FILTERS[status](timezone.now()))
    page = Paginator(listings, ADMIN_PAGE_SIZE).get_page(params.get('lpage'))
    return {'page': page, 'filters': {'lq': q, 'category': category, 'lstatus': status}}


@require_GET
@admin_required
def admin_users(request):
    """Staff-only JSON for the live user search: rendered rows + counts + pagination."""
    result = admin_user_search(request.GET)
    return JsonResponse(admin_page_json(request, result, 'partials/user_rows.html', 'users_result'))


@require_GET
@admin_required
def admin_listings(request):
    """Staff-only JSON for the live listing search."""
    result = admin_listing_search(request.GET)
    return JsonResponse(admin_page_json(request, result, 'partials/listing_rows.html', 'listings_result'))


def admin_page_json(request, result, template, name):
    page = result['page']
    return {
        'html': render_to_string(template, {name: result, 'user': request.user}, request=request),
        'counts': result.get('counts', {}),
        'total': page.paginator.count,
        'page': page.number,
        'num_pages': page.paginator.num_pages,
        'has_next': page.has_next(),
    }


def user_growth(now):
    """New users per month for the last GROWTH_MONTHS months, with bar heights in percent."""
    local_now = timezone.localtime(now)
    months = []
    year, month = local_now.year, local_now.month
    for _i in range(GROWTH_MONTHS):
        months.append((year, month))
        year, month = (year, month - 1) if month > 1 else (year - 1, 12)
    months.reverse()
    first = timezone.make_aware(datetime(*months[0], 1))
    counts = {
        (row['month'].year, row['month'].month): row['n']
        for row in User.objects.filter(date_joined__gte=first)
        .annotate(month=TruncMonth('date_joined')).values('month').annotate(n=Count('id'))
    }
    peak = max(counts.values(), default=0) or 1
    return [
        {
            'label': formats.date_format(datetime(y, m, 1), 'M'),
            'count': counts.get((y, m), 0),
            'height': round(100 * counts.get((y, m), 0) / peak),
        }
        for y, m in months
    ]


# --- Admin actions ---------------------------------------------------------

@require_POST
@admin_required
def toggle_user(request, pk):
    target = get_object_or_404(User, pk=pk)
    back = f"{reverse('dashboard')}#users"
    if target.is_admin:
        return reply(request, False, _('Administrator accounts are managed in Django admin.'), back)
    target.is_active = not target.is_active
    target.save(update_fields=['is_active'])
    if target.is_active:
        message = _('%(name)s has been activated.') % {'name': target.username}
    else:
        message = _('%(name)s has been deactivated.') % {'name': target.username}
    return reply(request, True, message, back, is_active=target.is_active)


@require_POST
@admin_required
def remove_listing(request, pk):
    with transaction.atomic():
        item = get_object_or_404(AuctionItem.objects.select_for_update(), pk=pk)
        if item.status == AuctionItem.Status.REMOVED:
            message = _('This listing was already removed.')
        else:
            item.status = AuctionItem.Status.REMOVED
            item.save(update_fields=['status'])
            message = _('“%(title)s” has been removed.') % {'title': item.title}
    return reply(request, True, message, safe_next(request, f"{reverse('dashboard')}#listings"))


@require_POST
@admin_required
def update_exchange_rate(request):
    rate = get_object_or_404(ExchangeRate, currency=Currency.IQD)
    form = ExchangeRateForm(request.POST, instance=rate)
    back = f"{reverse('dashboard')}#exchange-rate"
    if not form.is_valid():
        return reply(request, False, ' '.join(form.errors.get('rate', [])), back)
    rate = form.save(commit=False)
    rate.updated_by = request.user
    rate.save()
    shown = f'{rate.rate.normalize():f}'
    return reply(request, True, _('The exchange rate is now 1 USD = %(rate)s IQD.') % {'rate': shown}, back,
                 rate=shown)


# --- Notifications, watchlist, reports -------------------------------------

@require_POST
@login_required
def mark_notifications_read(request):
    request.user.notifications.filter(is_read=False).update(is_read=True)
    back = safe_next(request, f"{reverse('dashboard')}#notifications")
    return reply(request, True, _('All notifications are marked as read.'), back)


@require_POST
@login_required
def toggle_watchlist(request, pk):
    item = get_object_or_404(AuctionItem.objects.exclude(status=AuctionItem.Status.REMOVED), pk=pk)
    entry = Watchlist.objects.filter(user=request.user, item=item).first()
    if entry:
        entry.delete()
        message, watching = _('Removed from your watchlist.'), False
    else:
        Watchlist.objects.create(user=request.user, item=item)
        message, watching = _('Added to your watchlist.'), True
    return reply(request, True, message, safe_next(request, reverse('item_detail', args=[item.pk])),
                 watching=watching)


@login_required
def report_listing(request, pk):
    item = get_object_or_404(AuctionItem.objects.exclude(status=AuctionItem.Status.REMOVED), pk=pk)
    if request.method != 'POST':
        return redirect('item_detail', pk=item.pk)
    if item.seller_id == request.user.pk:
        raise PermissionDenied
    form = ReportForm(request.POST)
    back = reverse('item_detail', args=[item.pk])
    if not form.is_valid():
        return reply(request, False, _('Please describe the problem (up to 500 characters).'), back)
    admins = User.objects.filter(role=User.Role.ADMIN, is_active=True)
    Notification.objects.bulk_create(
        Notification(user=admin, item=item, kind=Notification.Kind.REPORT, message=form.cleaned_data['reason'])
        for admin in admins
    )
    return reply(request, True, _('Thank you. The administrators have been notified.'), back)


@seller_required
def create_auction(request):
    form = AuctionItemForm(request.POST or None, request.FILES or None, currency=request.user.preferred_currency)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            item = form.save(commit=False)
            item.seller = request.user
            item.status = status_for_start(item.start_time)
            item.save()
            form.save_images(item)
        messages.success(request, _('Your listing has been published.'))
        return redirect('item_detail', pk=item.pk)
    return render(request, 'auctions/create_auction.html', {'form': form, 'category_icons': category_icon_map()})


@seller_required
def edit_auction(request, pk):
    # The row lock stops a bid from slipping in while prices or times are being changed.
    with transaction.atomic():
        item = get_object_or_404(AuctionItem.objects.select_for_update(), pk=pk)
        if item.seller_id != request.user.pk:
            raise PermissionDenied
        if not item.is_live_status or item.has_ended:
            messages.error(request, _('This auction has ended and can no longer be edited.'))
            return redirect('item_detail', pk=item.pk)

        form = AuctionItemForm(
            request.POST or None, request.FILES or None, instance=item, currency=request.user.preferred_currency
        )
        if request.method == 'POST' and form.is_valid():
            item = form.save(commit=False)
            if not form.locked:
                item.status = status_for_start(item.start_time)
            item.save()
            form.save_images(item)
            messages.success(request, _('Your listing has been updated.'))
            return redirect('item_detail', pk=item.pk)

        return render(request, 'auctions/create_auction.html', {
            'form': form,
            'item': item,
            'existing_images': item.images.all(),
            'category_icons': category_icon_map(),
        })


def register(request):
    if request.user.is_authenticated:
        return redirect('landing')
    form = RegisterForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.save()
        login(request, user)
        messages.success(request, _('Welcome, %(name)s! Your account has been created.') % {'name': user.username})
        # The landing view sends sellers to the dashboard and buyers to the auctions list.
        return redirect('landing')
    return render(request, 'registration/register.html', {'form': form})


@login_required
def profile(request):
    form = ProfileForm(request.POST or None, instance=request.user)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, _('Your profile has been updated.'))
        return redirect('profile')
    return render(request, 'registration/profile.html', {'form': form})


@login_required
def settings_page(request):
    """App-style settings: account links, language, preferred currency, notifications, logout."""
    form = CurrencyForm(request.POST or None, instance=request.user)
    if request.method == 'POST':
        if form.is_valid():
            form.save()
            return reply(request, True, _('Your preferred currency has been saved.'), reverse('settings'))
        return reply(request, False, _('Please choose a valid currency.'), reverse('settings'))
    return render(request, 'settings.html', {'currency_form': form})


class PasswordChangeView(auth_views.PasswordChangeView):
    """Django's password change for logged-in users, with a toast and a return to Settings."""

    template_name = 'registration/password_change_form.html'

    def get_success_url(self):
        return reverse('settings')

    def form_valid(self, form):
        messages.success(self.request, _('Your password has been changed.'))
        return super().form_valid(form)


class LogoutView(auth_views.LogoutView):
    """POST-only logout (Django default) that lands on the login page with a toast."""

    next_page = 'login'

    def post(self, request, *args, **kwargs):
        response = super().post(request, *args, **kwargs)
        messages.success(request, _('You have been logged out successfully.'))
        return response
