from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from django.utils.translation import gettext_lazy as _

from .models import AuctionItem, Bid, Category, ExchangeRate, ItemImage, Notification, User, Watchlist


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    list_display = ('username', 'email', 'phone', 'role', 'preferred_currency', 'is_active', 'date_joined')
    list_filter = ('role', 'is_active', 'preferred_currency')
    search_fields = ('username', 'email', 'phone', 'first_name', 'last_name')
    # is_staff and is_superuser follow the role (see User.save), so they are read-only here.
    readonly_fields = ('is_staff', 'is_superuser', 'last_login', 'date_joined')
    fieldsets = (
        (None, {'fields': ('username', 'password')}),
        (_('Personal info'), {'fields': ('first_name', 'last_name', 'email', 'phone', 'preferred_currency')}),
        (_('Role and status'), {'fields': ('role', 'is_active', 'is_staff', 'is_superuser')}),
        (_('Important dates'), {'fields': ('last_login', 'date_joined')}),
    )
    add_fieldsets = (
        (None, {'classes': ('wide',), 'fields': ('username', 'email', 'phone', 'role', 'password1', 'password2')}),
    )


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'name_ar')
    search_fields = ('name', 'name_ar', 'description')


class ItemImageInline(admin.TabularInline):
    model = ItemImage
    extra = 0


@admin.register(AuctionItem)
class AuctionItemAdmin(admin.ModelAdmin):
    list_display = ('title', 'seller', 'category', 'status', 'starting_price', 'start_time', 'end_time', 'winner')
    list_filter = ('status', 'category', 'start_time', 'end_time')
    search_fields = ('title', 'description', 'seller__username')
    raw_id_fields = ('seller', 'winner')
    inlines = [ItemImageInline]


@admin.register(Bid)
class BidAdmin(admin.ModelAdmin):
    list_display = ('item', 'bidder', 'amount', 'timestamp')
    list_filter = ('timestamp',)
    search_fields = ('item__title', 'bidder__username')
    raw_id_fields = ('item', 'bidder')


@admin.register(Watchlist)
class WatchlistAdmin(admin.ModelAdmin):
    list_display = ('user', 'item', 'date_added')
    search_fields = ('user__username', 'item__title')
    raw_id_fields = ('user', 'item')


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ('user', 'kind', 'item', 'is_read', 'timestamp')
    list_filter = ('kind', 'is_read', 'timestamp')
    search_fields = ('user__username', 'item__title', 'message')
    raw_id_fields = ('user', 'item')


@admin.register(ExchangeRate)
class ExchangeRateAdmin(admin.ModelAdmin):
    list_display = ('currency', 'rate', 'updated_at', 'updated_by')
    readonly_fields = ('updated_at', 'updated_by')

    def save_model(self, request, obj, form, change):
        obj.updated_by = request.user
        super().save_model(request, obj, form, change)
