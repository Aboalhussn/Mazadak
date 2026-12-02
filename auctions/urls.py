from django.urls import path

from . import views

urlpatterns = [
    path('', views.landing, name='landing'),
    path('auctions/', views.home, name='home'),
    path('auctions/', views.home, name='auction_list'),  # same page; 'home' kept so existing links keep working
    path('auction/create/', views.create_auction, name='create_auction'),
    path('auction/<int:pk>/', views.item_detail, name='item_detail'),
    path('auction/<int:pk>/edit/', views.edit_auction, name='edit_auction'),
    path('auction/<int:pk>/bid/', views.place_bid, name='place_bid'),
    path('auction/<int:pk>/status/', views.auction_status, name='auction_status'),
    path('auction/<int:pk>/watch/', views.toggle_watchlist, name='toggle_watchlist'),
    path('auction/<int:pk>/report/', views.report_listing, name='report_listing'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('results/', views.results, name='results'),
    path('settings/', views.settings_page, name='settings'),
    path('notifications/read/', views.mark_notifications_read, name='mark_notifications_read'),
    path('admin-panel/users/', views.admin_users, name='admin_users'),
    path('admin-panel/users/<int:pk>/toggle/', views.toggle_user, name='toggle_user'),
    path('admin-panel/listings/', views.admin_listings, name='admin_listings'),
    path('admin-panel/auction/<int:pk>/remove/', views.remove_listing, name='remove_listing'),
    path('admin-panel/exchange-rate/', views.update_exchange_rate, name='update_exchange_rate'),
    path('accounts/register/', views.register, name='register'),
    path('accounts/profile/', views.profile, name='profile'),
    path('accounts/password/change/', views.PasswordChangeView.as_view(), name='password_change'),
]
