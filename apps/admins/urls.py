from django.urls import path
from . import views

app_name = 'admins'

urlpatterns = [
    path('dashboard/', views.dashboard, name='dashboard'),
    
    path('instructors/', views.instructors, name='instructors'),
    path('instructors/<int:instructor_id>/', views.instructor_detail, name='instructor_detail'),
    path('instructors/<int:instructor_id>/approve/', views.instructor_approve, name='instructor_approve'),
    path('instructors/<int:instructor_id>/suspend/', views.instructor_suspend, name='instructor_suspend'),
    path('instructors/<int:instructor_id>/delete/', views.instructor_delete, name='instructor_delete'),
    
    path('instructors/documents/', views.instructor_documents, name='instructor_documents'),
    path('instructors/documents/<int:document_id>/approve/', views.document_approve, name='document_approve'),
    path('instructors/documents/<int:document_id>/reject/', views.document_reject, name='document_reject'),
    
    path('students/', views.students, name='students'),
    path('students/<int:student_id>/', views.student_detail, name='student_detail'),
    path('students/<int:student_id>/activate/', views.student_activate, name='student_activate'),
    path('students/<int:student_id>/deactivate/', views.student_deactivate, name='student_deactivate'),
    path('students/<int:student_id>/delete/', views.student_delete, name='student_delete'),
    
    path('bookings/', views.bookings, name='bookings'),
    path('bookings/<int:booking_id>/', views.booking_detail, name='booking_detail'),
    path('bookings/<int:booking_id>/cancel/', views.booking_cancel, name='booking_cancel'),
    path('bookings/<int:booking_id>/complete/', views.booking_complete, name='booking_complete'),
    
    path('sessions/', views.sessions, name='sessions'),
    path('sessions/<int:session_id>/approve/', views.session_approve, name='session_approve'),
    path('sessions/<int:session_id>/reject/', views.session_reject, name='session_reject'),
    path('sessions/<int:session_id>/toggle/', views.session_toggle, name='session_toggle'),
    path('sessions/<int:session_id>/delete/', views.session_delete, name='session_delete'),
    
    path('subjects/', views.subjects, name='subjects'),
    path('subjects/create/', views.subject_create, name='subject_create'),
    path('subjects/<int:subject_id>/update/', views.subject_update, name='subject_update'),
    path('subjects/<int:subject_id>/toggle/', views.subject_toggle, name='subject_toggle'),
    path('subjects/<int:subject_id>/delete/', views.subject_delete, name='subject_delete'),
    
    path('payouts/', views.payouts, name='payouts'),
    path('payouts/<int:payout_id>/approve/', views.payout_approve, name='payout_approve'),
    path('payouts/<int:payout_id>/reject/', views.payout_reject, name='payout_reject'),
    
    path('coupons/', views.coupons, name='coupons'),
    path('coupons/create/', views.coupon_create, name='coupon_create'),
    path('coupons/<int:coupon_id>/update/', views.coupon_update, name='coupon_update'),
    path('coupons/<int:coupon_id>/toggle/', views.coupon_toggle, name='coupon_toggle'),
    path('coupons/<int:coupon_id>/delete/', views.coupon_delete, name='coupon_delete'),
    
    path('reviews/', views.reviews, name='reviews'),
    path('reviews/<int:review_id>/approve/', views.review_approve, name='review_approve'),
    path('reviews/<int:review_id>/flag/', views.review_flag, name='review_flag'),
    path('reviews/<int:review_id>/delete/', views.review_delete, name='review_delete'),
    
    path('tickets/', views.support_tickets, name='support_tickets'),
    path('tickets/<int:ticket_id>/status/', views.ticket_update_status, name='ticket_update_status'),
    path('tickets/<int:ticket_id>/reply/', views.ticket_reply, name='ticket_reply'),
    path('tickets/<int:ticket_id>/delete/', views.ticket_delete, name='ticket_delete'),
    
    path('settings/', views.admins_settings, name='settings'),
    path('settings/security/', views.settings_security, name='settings_security'),
    path('settings/platform/', views.settings_platform, name='settings_platform'),
    path('settings/faqs/', views.settings_faqs, name='settings_faqs'),
    path('settings/faqs/add/', views.add_faq, name='add_faq'),
    path('settings/faqs/edit/<int:faq_id>/', views.edit_faq, name='edit_faq'),
    path('settings/faqs/toggle/<int:faq_id>/', views.toggle_faq_status, name='toggle_faq_status'),
    path('settings/faqs/delete/<int:faq_id>/', views.delete_faq, name='delete_faq'),
    path('settings/delete-photo/', views.delete_profile_photo, name='delete_profile_photo'),
    
    path('announcements/', views.announcements_list, name='announcements'),
    path('announcements/create/', views.create_announcement, name='create_announcement'),
    path('announcements/<int:announcement_id>/edit/', views.edit_announcement, name='edit_announcement'),
    path('announcements/<int:announcement_id>/view/', views.view_announcement, name='view_announcement'),
    path('announcements/<int:announcement_id>/toggle-status/', views.toggle_announcement_status, name='toggle_announcement_status'),
    path('announcements/<int:announcement_id>/delete/', views.delete_announcement, name='delete_announcement'),
]
