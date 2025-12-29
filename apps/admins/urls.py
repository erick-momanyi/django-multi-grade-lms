from django.urls import path
from . import views

app_name = 'admins'

urlpatterns = [
    path('dashboard/', views.dashboard, name='dashboard'),
    
    # Instructors
    path('instructors/', views.instructors, name='instructors'),
    path('instructors/<int:instructor_id>/', views.instructor_detail, name='instructor_detail'),
    path('instructors/<int:instructor_id>/approve/', views.instructor_approve, name='instructor_approve'),
    path('instructors/<int:instructor_id>/suspend/', views.instructor_suspend, name='instructor_suspend'),
    path('instructors/<int:instructor_id>/delete/', views.instructor_delete, name='instructor_delete'),
    
    # Students
    path('students/', views.students, name='students'),
    path('students/<int:student_id>/', views.student_detail, name='student_detail'),
    path('students/<int:student_id>/activate/', views.student_activate, name='student_activate'),
    path('students/<int:student_id>/deactivate/', views.student_deactivate, name='student_deactivate'),
    path('students/<int:student_id>/delete/', views.student_delete, name='student_delete'),
    
    # Bookings
    path('bookings/', views.bookings, name='bookings'),
    path('bookings/<int:booking_id>/', views.booking_detail, name='booking_detail'),
    path('bookings/<int:booking_id>/cancel/', views.booking_cancel, name='booking_cancel'),
    path('bookings/<int:booking_id>/confirm/', views.booking_confirm, name='booking_confirm'),
    path('bookings/<int:booking_id>/complete/', views.booking_complete, name='booking_complete'),
    
    # Sessions
    path('sessions/', views.sessions, name='sessions'),
    path('sessions/<int:session_id>/approve/', views.session_approve, name='session_approve'),
    path('sessions/<int:session_id>/reject/', views.session_reject, name='session_reject'),
    path('sessions/<int:session_id>/deactivate/', views.session_deactivate, name='session_deactivate'),
    path('sessions/<int:session_id>/delete/', views.session_delete, name='session_delete'),
    path('sessions/<int:session_id>/activate/', views.session_activate, name='session_activate'),
    path('revenue/', views.revenue, name='revenue'),
    path('payouts/', views.payouts, name='payouts'),
    path('payouts/<int:payout_id>/approve/', views.payout_approve, name='payout_approve'),
    path('payouts/<int:payout_id>/reject/', views.payout_reject, name='payout_reject'),
    path('coupons/', views.coupons, name='coupons'),
    path('coupons/create/', views.coupon_create, name='coupon_create'),
    path('coupons/<int:coupon_id>/update/', views.coupon_update, name='coupon_update'),
    path('coupons/<int:coupon_id>/delete/', views.coupon_delete, name='coupon_delete'),
    path('reviews/', views.reviews, name='reviews'),
    path('reviews/<int:review_id>/approve/', views.review_approve, name='review_approve'),
    path('reviews/<int:review_id>/flag/', views.review_flag, name='review_flag'),
    path('reviews/<int:review_id>/delete/', views.review_delete, name='review_delete'),
    path('reports/', views.reports, name='reports'),
    path('settings/', views.settings, name='settings'),
    path('settings/security/', views.settings_security, name='settings_security'),
    path('settings/notifications/', views.settings_notifications, name='settings_notifications'),
    path('settings/delete-photo/', views.delete_profile_photo, name='delete_profile_photo'),
    path('settings/toggle-2fa/', views.toggle_two_factor, name='toggle_two_factor'),
    path('settings/platform/', views.settings_platform, name='settings_platform'),
    path('settings/faqs/', views.settings_faqs, name='settings_faqs'),
    path('settings/faqs/add/', views.add_faq, name='add_faq'),
    path('settings/faqs/edit/<int:faq_id>/', views.edit_faq, name='edit_faq'),
    path('settings/faqs/toggle/<int:faq_id>/', views.toggle_faq_status, name='toggle_faq_status'),
    path('settings/faqs/delete/<int:faq_id>/', views.delete_faq, name='delete_faq'),
    path('tickets/', views.support_tickets, name='support_tickets'),
    path('tickets/<int:ticket_id>/status/', views.ticket_update_status, name='ticket_update_status'),
    path('tickets/<int:ticket_id>/assign/', views.ticket_assign, name='ticket_assign'),
    path('tickets/<int:ticket_id>/reply/', views.ticket_reply, name='ticket_reply'),
    path('tickets/<int:ticket_id>/delete/', views.ticket_delete, name='ticket_delete'),
    path('activity-logs/', views.activity_logs, name='activity_logs'),
]
