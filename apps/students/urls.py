from django.urls import path
from . import views

app_name = 'students'

urlpatterns = [
    # Dashboard and Profile
    path('dashboard/', views.dashboard, name='dashboard'),
    path('profile/', views.profile, name='profile'),
    
    # Sessions Management
    path('sessions/', views.sessions, name='sessions'),
    path('sessions/<int:session_id>/book/', views.booking, name='booking'),
    path('reviews/', views.reviews, name='reviews'),
    
    # Favorites and Reviews
    path('favorites/', views.favorites, name='favorites'),
    path('reviews/', views.reviews, name='reviews'),
    
    # Payment and Billing
    path('payment-history/', views.payment_history, name='payment_history'),
    
    # Communication
    path('messages/', views.student_messages, name='messages'),
    path('tickets/', views.tickets, name='tickets'),
    path('tickets/delete/<str:ticket_id>/', views.delete_ticket, name='delete_ticket'),
    
    # Settings
    path('settings/', views.student_settings, name='settings'),
    path('settings/security/', views.settings_security, name='settings_security'),
    path('settings/notifications/', views.settings_notifications, name='settings_notifications'),
    path('settings/delete-photo/', views.delete_profile_photo, name='delete_profile_photo'),
    path('settings/toggle-2fa/', views.toggle_two_factor, name='toggle_two_factor'),
    path('settings/delete-account/', views.delete_account, name='delete_account'),
    
    # Booking Flow - AJAX Endpoints
    path('booking/update-price/', views.update_booking_price, name='update_booking_price'),
    path('booking/validate-coupon/', views.validate_coupon, name='validate_coupon'),
    path('booking/create-payment-intent/', views.create_payment_intent, name='create_payment_intent'),
    path('booking/complete/', views.complete_booking, name='complete_booking'),
    path('booking/success/<str:booking_id>/', views.booking_success, name='booking_success'),
    path('booking/<str:booking_id>/', views.booking_detail, name='booking_detail'),
]
