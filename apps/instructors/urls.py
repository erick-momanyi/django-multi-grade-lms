from django.urls import path
from . import views

app_name = 'instructors'

urlpatterns = [
    path('dashboard/', views.instructor_dashboard, name='dashboard'),
    path('pending-approval/', views.pending_approval, name='pending_approval'),
    path('profile/', views.instructor_profile, name='profile'),
    path('profile/delete-photo/', views.delete_profile_photo, name='delete_profile_photo'),
    
    path('sessions/', views.instructor_sessions, name='sessions'),
    path('sessions/add/', views.add_session, name='add_session'),
    path('sessions/<int:session_id>/edit/', views.edit_session, name='edit_session'),
    path('sessions/<int:session_id>/delete/', views.delete_session, name='delete_session'),
    
    path('bookings/', views.bookings, name='bookings'),
    path('bookings/<str:booking_id>/', views.booking_detail, name='booking_detail'),
    path('bookings/<str:booking_id>/complete/', views.mark_booking_completed, name='mark_booking_completed'),
    path('bookings/<str:booking_id>/cancel/', views.cancel_booking, name='cancel_booking'),
    path('bookings/<str:booking_id>/meeting-link/', views.update_meeting_link, name='update_meeting_link'),
    
    path('students/', views.students, name='students'),
    path('students/grid/', views.students_grid, name='students_grid'),
    path('students/<int:student_id>/', views.student_detail, name='student_detail'),
    
    path('earnings/', views.earnings, name='earnings'),
    path('payout/', views.payout, name='payout'),
    path('payout/request/', views.request_payout, name='request_payout'),
    # path('statements/', views.statements, name='statements'),
    path('invoice/<str:booking_id>/', views.view_invoice, name='view_invoice'),
    
    path('reviews/', views.reviews, name='reviews'),
    
    path('tickets/', views.tickets, name='tickets'),
    path('tickets/<str:ticket_id>/delete/', views.delete_ticket, name='delete_ticket'),
    
    path('settings/', views.instructor_settings, name='settings'),
    path('settings/security/', views.settings_security, name='settings_security'),
    # path('settings/notifications/', views.settings_notifications, name='settings_notifications'),
    path('settings/availability/', views.settings_availability, name='settings_availability'),
    path('settings/upload/', views.upload_document, name='upload_document'),
    # path('settings/toggle-2fa/', views.toggle_two_factor, name='toggle_two_factor'),
    
    path('announcements/', views.announcements_list, name='announcements'),
    path('announcements/<int:announcement_id>/mark-read/', views.mark_announcement_read, name='mark_announcement_read'),
]
