from django.urls import path
from . import views

app_name = 'students'

urlpatterns = [
    path('dashboard/', views.dashboard, name='dashboard'),
    path('profile/', views.profile, name='profile'),
    
    path('sessions/', views.sessions, name='sessions'),

    # Browsing and booking, kept inside the console for signed-in students
    path('find-sessions/', views.browse, name='browse'),
    path('find-sessions/<int:session_id>/', views.session_detail, name='session_detail'),

    path('instructors/', views.instructors, name='instructors'),
    path('instructors/<int:instructor_id>/', views.instructor_detail, name='instructor_detail'),
    path('sessions/<int:session_id>/book/', views.booking, name='booking'),
    
    path('reviews/', views.reviews, name='reviews'),
    
    path('payment-history/', views.payment_history, name='payment_history'),
    
    path('tickets/', views.tickets, name='tickets'),
    path('tickets/delete/<str:ticket_id>/', views.delete_ticket, name='delete_ticket'),
    
    path('settings/', views.student_settings, name='settings'),
    path('settings/security/', views.settings_security, name='settings_security'),
    path('settings/notifications/', views.settings_notifications, name='settings_notifications'),
    path('settings/delete-photo/', views.delete_profile_photo, name='delete_profile_photo'),
    path('settings/toggle-2fa/', views.toggle_two_factor, name='toggle_two_factor'),
    
    path('booking/update-price/', views.update_booking_price, name='update_booking_price'),
    path('booking/validate-coupon/', views.validate_coupon, name='validate_coupon'),
    path('booking/create-payment-intent/', views.create_payment_intent, name='create_payment_intent'),
    path('booking/complete/', views.complete_booking, name='complete_booking'),
    path('booking/success/<str:booking_id>/', views.booking_success, name='booking_success'),
    path('booking/<str:booking_id>/', views.booking_detail, name='booking_detail'),
    path('booking/<str:booking_id>/calendar.ics', views.booking_ics, name='booking_ics'),
    path('get-booked-sessions/', views.get_booked_sessions, name='get_booked_sessions'),
    
    path('debug-availability/<int:session_id>/', views.debug_availability, name='debug_availability'),
    path('announcements/', views.announcements_list, name='announcements'),
    path('announcements/<int:announcement_id>/mark-read/', views.mark_announcement_read, name='mark_announcement_read'),
]

