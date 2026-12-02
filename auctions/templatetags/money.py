"""Display helpers for templates and JSON.

{% money amount %}       a stored USD amount in the viewer's currency (docs/architecture.md §5)
{{ dt|when }}             "31 أكتوبر 2026 · 11:28 ص" / "Oct 31, 2026 · 11:28 AM" on one line (bug 5)
{{ dt|ago }}              "الآن" under a minute, otherwise "منذ 5 دقائق" (bug 8)
{{ dt|countdown }}        "2 ي · 23 س · 59 د" with each unit isolated, so Arabic cannot reorder it (bug 1)
{{ name|initials }}       avatar initials
"""

from django import template
from django.utils import formats, timezone
from django.utils.html import format_html, format_html_join
from django.utils.timesince import timesince
from django.utils.translation import get_language, gettext, pgettext

from ..models import Currency, ExchangeRate

register = template.Library()


def _viewer_currency_and_rate(context):
    request = context.get('request')
    user = getattr(request, 'user', None)
    currency = user.preferred_currency if user is not None and user.is_authenticated else Currency.USD
    if request is None:
        return currency, ExchangeRate.rate_for(currency)
    # One rate lookup per request, however many amounts the page shows.
    rates = request.__dict__.setdefault('_exchange_rates', {})
    if currency not in rates:
        rates[currency] = ExchangeRate.rate_for(currency)
    return currency, rates[currency]


def format_money(amount, currency):
    if currency == Currency.USD:
        return f'${amount:,.2f}'
    symbol = 'د.ع' if get_language() == 'ar' else 'IQD'
    return f'{amount:,.0f} {symbol}'


@register.simple_tag(takes_context=True)
def money(context, amount_usd, round_up=False):
    if amount_usd is None:
        return ''
    currency, rate = _viewer_currency_and_rate(context)
    return format_money(ExchangeRate.from_usd(amount_usd, currency, rate, round_up=round_up), currency)


@register.simple_tag(takes_context=True)
def viewer_currency(context):
    return _viewer_currency_and_rate(context)[0]


def format_when(value):
    """Date and 12-hour time in Baghdad time, in the active language."""
    if not value:
        return ''
    local = timezone.localtime(value) if timezone.is_aware(value) else value
    arabic = get_language() == 'ar'
    day = formats.date_format(local, 'j F Y' if arabic else 'M j, Y')
    hour = local.hour % 12 or 12
    suffix = ('م' if local.hour >= 12 else 'ص') if arabic else ('PM' if local.hour >= 12 else 'AM')
    return f'{day} · {hour}:{local.minute:02d} {suffix}'


@register.filter
def when(value):
    return format_when(value)


@register.filter
def ago(value):
    if not value:
        return ''
    if (timezone.now() - value).total_seconds() < 60:
        return gettext('Just now')
    return gettext('%(time)s ago') % {'time': timesince(value).split(',')[0]}


def countdown_units(seconds):
    """[(number, unit label)] for a remaining time: days/hours/minutes, or hours/minutes/seconds under a day."""
    seconds = max(0, int(seconds))
    days, rest = divmod(seconds, 86400)
    hours, rest = divmod(rest, 3600)
    minutes, secs = divmod(rest, 60)
    labels = {
        'd': pgettext('days abbreviation', 'd'),
        'h': pgettext('hours abbreviation', 'h'),
        'm': pgettext('minutes abbreviation', 'm'),
        's': pgettext('seconds abbreviation', 's'),
    }
    if days:
        return [(days, labels['d']), (f'{hours:02d}', labels['h']), (f'{minutes:02d}', labels['m'])]
    return [(f'{hours:02d}', labels['h']), (f'{minutes:02d}', labels['m']), (f'{secs:02d}', labels['s'])]


@register.filter
def countdown(target):
    """Server-rendered first frame of a countdown; static/js/countdown.js keeps it ticking."""
    if not target:
        return ''
    units = countdown_units((target - timezone.now()).total_seconds())
    return format_html_join(
        format_html('<span class="cd-sep" aria-hidden="true"> · </span>'),
        '<bdi class="cd-unit"><b>{}</b> {}</bdi>',
        units,
    )


@register.filter
def initials(user):
    name = (user.get_full_name() or user.username) if hasattr(user, 'username') else str(user)
    return (''.join(part[0] for part in name.split()[:2]) or name[:1]).upper()
