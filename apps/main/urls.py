from django.urls import path
from . import views

app_name = 'main'

urlpatterns = [
    path('', views.home, name='home'),
    path('about/', views.about, name='about'),
    path('contact/', views.contact, name='contact'),
    path('faq/', views.faq, name='faq'),
    path('pricing/', views.pricing, name='pricing'),
    path('how-it-works/', views.how_it_works, name='how_it_works'),
    path('terms/', views.terms, name='terms'),
    path('privacy/', views.privacy, name='privacy'),
    path('all-instructors/', views.instructors, name='instructors'),
    path('all-instructors/<int:instructor_id>/', views.instructor_detail, name='instructor_detail'),
    path('all-sessions/', views.sessions_list, name='sessions_list'),
    path('all-sessions/<int:session_id>/', views.session_detail, name='session_detail'),
    path('subscribe-newsletter/', views.subscribe_newsletter, name='subscribe_newsletter'),
]