import re
from decimal import Decimal

from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from .models import AuctionItem, Category, Currency, ExchangeRate, ItemImage, User

MAX_IMAGES = 8
MAX_IMAGE_BYTES = 5 * 1024 * 1024


PHONE_RE = re.compile(r'^\+?\d{7,15}$')


def clean_phone_number(value):
    """Keep digits and a leading +; accept spaces, dashes, dots and brackets while typing."""
    phone = re.sub(r'[\s\-().]', '', value or '')
    if not PHONE_RE.match(phone):
        raise forms.ValidationError(_('Enter a valid phone number, for example 07701234567 or +9647701234567.'))
    return phone


def phone_field():
    return forms.CharField(
        label=_('Phone number'),
        max_length=20,
        help_text=_("Only administrators see it, and the seller sees the winner's number when an auction ends."),
        widget=forms.TextInput(attrs={
            'type': 'tel', 'inputmode': 'tel', 'autocomplete': 'tel', 'placeholder': '07XX XXX XXXX',
        }),
    )


def _email_taken(email, exclude_pk=None):
    users = User.objects.filter(email__iexact=email)
    if exclude_pk is not None:
        users = users.exclude(pk=exclude_pk)
    return users.exists()


class RegisterForm(UserCreationForm):
    # Administrator accounts are created by an admin or with createsuperuser, never here.
    role = forms.ChoiceField(
        label=_('I want to'),
        choices=[
            (User.Role.BUYER, _('Buy items (buyer)')),
            (User.Role.SELLER, _('Sell items (seller)')),
        ],
        initial=User.Role.BUYER,
    )

    phone = phone_field()

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ('username', 'email', 'phone', 'role')

    def clean_email(self):
        email = self.cleaned_data['email']
        if _email_taken(email):
            raise forms.ValidationError(_('An account with this email already exists.'))
        return email

    def clean_phone(self):
        return clean_phone_number(self.cleaned_data['phone'])


class CurrencyForm(forms.ModelForm):
    """Settings page: the preferred currency on its own."""

    class Meta:
        model = User
        fields = ('preferred_currency',)


class ProfileForm(forms.ModelForm):
    phone = phone_field()

    class Meta:
        model = User
        fields = ('first_name', 'last_name', 'email', 'phone', 'preferred_currency')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Buyers and sellers must keep a contact number; administrators may leave it empty.
        if self.instance.role == User.Role.ADMIN:
            self.fields['phone'].required = False

    def clean_phone(self):
        value = self.cleaned_data['phone']
        if not value and not self.fields['phone'].required:
            return ''
        return clean_phone_number(value)

    def clean_email(self):
        email = self.cleaned_data['email']
        if _email_taken(email, exclude_pk=self.instance.pk):
            raise forms.ValidationError(_('An account with this email already exists.'))
        return email


# --- Auction listings ------------------------------------------------------

class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleImageField(forms.ImageField):
    """Accepts several uploaded files; each one is checked by Pillow as an image."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault('widget', MultipleFileInput(attrs={'accept': 'image/*'}))
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        files = data if isinstance(data, (list, tuple)) else [data]
        cleaned = [super(MultipleImageField, self).clean(f, initial) for f in files if f]
        for f in cleaned:
            if f.size > MAX_IMAGE_BYTES:
                raise forms.ValidationError(
                    _('Each photo must be 5 MB or smaller (%(name)s is too large).') % {'name': f.name}
                )
        return cleaned


DATETIME_WIDGET = forms.DateTimeInput(attrs={'type': 'datetime-local'}, format='%Y-%m-%dT%H:%M')
PRICE_FIELDS = ('starting_price', 'min_increment')
LOCKED_FIELDS = PRICE_FIELDS + ('start_time', 'end_time')


class AuctionItemForm(forms.ModelForm):
    """Prices are typed in the seller's currency and stored in USD (docs/architecture.md §5)."""

    images = MultipleImageField(
        label=_('Photos'),
        required=False,
        help_text=_('Up to 8 photos, 5 MB each. The first photo is the cover.'),
    )
    remove_images = forms.ModelMultipleChoiceField(
        queryset=ItemImage.objects.none(),
        required=False,
        widget=forms.CheckboxSelectMultiple,
        label=_('Remove photos'),
    )

    class Meta:
        model = AuctionItem
        fields = ('title', 'description', 'category', 'starting_price', 'min_increment', 'start_time', 'end_time')
        widgets = {
            'description': forms.Textarea(attrs={'rows': 5}),
            'start_time': DATETIME_WIDGET,
            'end_time': DATETIME_WIDGET,
        }
        labels = {
            'start_time': _('Opening date and time'),
            'end_time': _('Closing date and time'),
        }

    def __init__(self, *args, currency=Currency.USD, **kwargs):
        super().__init__(*args, **kwargs)
        self.currency = currency
        self.rate = ExchangeRate.rate_for(currency)
        self.is_edit = self.instance.pk is not None
        # Once a bid exists, changing prices or times would invalidate accepted bids.
        self.locked = self.is_edit and self.instance.bids.exists()

        whole_units = currency != Currency.USD
        labels = {
            'starting_price': _('Starting price (%(currency)s)'),
            'min_increment': _('Minimum bid increment (%(currency)s)'),
        }
        for name in PRICE_FIELDS:
            self.fields[name] = forms.DecimalField(
                label=labels[name] % {'currency': currency},
                max_digits=16,
                decimal_places=0 if whole_units else 2,
                min_value=Decimal('1') if whole_units else Decimal('0.01'),
            )
            if self.is_edit:
                self.initial[name] = ExchangeRate.from_usd(getattr(self.instance, name), currency, self.rate)

        if self.is_edit:
            self.fields['remove_images'].queryset = self.instance.images.all()
        else:
            del self.fields['remove_images']

        if self.locked:
            for name in LOCKED_FIELDS:
                self.fields[name].disabled = True
                self.fields[name].help_text = _('Locked because this item already has bids.')

        # Presentation-only hints for the step-by-step form (static/js/wizard.js, datetime.js).
        self.fields['category'].empty_label = _('Choose a category')
        self.fields['category'].widget.attrs.update({'data-icons-from': 'category-icons', 'data-placeholder': _('Choose a category')})
        self.fields['title'].widget.attrs.update({'placeholder': _('e.g. Vintage film camera')})
        self.fields['description'].widget.attrs.update({'placeholder': _('Condition, size, what is included…')})
        for name in PRICE_FIELDS:
            self.fields[name].widget.attrs.update({'data-positive': '', 'inputmode': 'decimal'})
        for name in ('start_time', 'end_time'):
            self.fields[name].widget.attrs['data-dt'] = ''
        self.fields['end_time'].widget.attrs['data-after'] = 'start_time'

    def clean(self):
        cleaned = super().clean()

        if self.locked:
            # Keep the stored values exactly (the form shows rounded money and drops seconds).
            for name in LOCKED_FIELDS:
                cleaned[name] = getattr(self.instance, name)
        else:
            for name in PRICE_FIELDS:
                value = cleaned.get(name)
                if value is None:
                    continue
                usd = ExchangeRate.to_usd(value, self.currency, self.rate)
                if usd <= 0:
                    self.add_error(name, _('This amount is too small. It must be at least 0.01 USD.'))
                else:
                    cleaned[name] = usd

            start, end = cleaned.get('start_time'), cleaned.get('end_time')
            if start and end:
                if end <= start:
                    self.add_error('end_time', _('The closing time must be later than the opening time.'))
                elif end <= timezone.now():
                    self.add_error('end_time', _('The closing time must be in the future.'))

        existing = self.instance.images.count() if self.is_edit else 0
        remaining = existing - len(cleaned.get('remove_images') or []) + len(cleaned.get('images') or [])
        if remaining < 1:
            self.add_error('images', _('Add at least one photo.'))
        elif remaining > MAX_IMAGES:
            self.add_error('images', _('An item can have at most %(max)d photos.') % {'max': MAX_IMAGES})
        return cleaned

    def save_images(self, item):
        for image in self.cleaned_data.get('remove_images') or []:
            image.image.delete(save=False)
            image.delete()
        for upload in self.cleaned_data.get('images') or []:
            ItemImage.objects.create(item=item, image=upload)


class SearchForm(forms.Form):
    """Home-page filters. Prices are in the viewer's currency."""

    q = forms.CharField(
        label=_('Search'),
        required=False,
        max_length=100,
        widget=forms.TextInput(attrs={'placeholder': _('Search by title or description'), 'type': 'search'}),
    )
    category = forms.ModelChoiceField(
        label=_('Category'), queryset=Category.objects.all(), required=False, empty_label=_('All categories')
    )
    min_price = forms.DecimalField(label=_('Min price'), required=False, min_value=0, max_digits=16)
    max_price = forms.DecimalField(label=_('Max price'), required=False, min_value=0, max_digits=16)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs['class'] = 'form-select' if isinstance(field, forms.ModelChoiceField) else 'form-control'

    def clean(self):
        cleaned = super().clean()
        low, high = cleaned.get('min_price'), cleaned.get('max_price')
        if low is not None and high is not None and low > high:
            raise forms.ValidationError(_('The minimum price cannot be greater than the maximum price.'))
        return cleaned


class BidForm(forms.Form):
    """Amount in the bidder's currency; cleaned_data['amount'] is USD. Business rules live in place_bid."""

    amount = forms.DecimalField(label=_('Your bid'), max_digits=16)

    def __init__(self, *args, currency=Currency.USD, **kwargs):
        super().__init__(*args, **kwargs)
        self.currency = currency
        self.rate = ExchangeRate.rate_for(currency)
        whole_units = currency != Currency.USD
        self.fields['amount'] = forms.DecimalField(
            label=_('Your bid (%(currency)s)') % {'currency': currency},
            max_digits=16,
            decimal_places=0 if whole_units else 2,
            min_value=Decimal('1') if whole_units else Decimal('0.01'),
        )

    def clean_amount(self):
        usd = ExchangeRate.to_usd(self.cleaned_data['amount'], self.currency, self.rate)
        if usd <= 0:
            raise forms.ValidationError(_('This amount is too small. It must be at least 0.01 USD.'))
        return usd


class ReportForm(forms.Form):
    """'Report listing' (owner decision 5): stored as a Notification to every administrator."""

    reason = forms.CharField(
        label=_('What is wrong with this listing?'),
        max_length=500,
        widget=forms.Textarea(attrs={'rows': 3, 'class': 'form-control'}),
    )


class ExchangeRateForm(forms.ModelForm):
    class Meta:
        model = ExchangeRate
        fields = ('rate',)
        labels = {'rate': _('Iraqi dinars per 1 US dollar')}
        widgets = {'rate': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.0001', 'min': '0.0001'})}

    def clean_rate(self):
        rate = self.cleaned_data['rate']
        if rate <= 0:
            raise forms.ValidationError(_('The exchange rate must be greater than zero.'))
        return rate
