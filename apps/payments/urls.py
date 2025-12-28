from django.urls import path
from . import views

app_name = 'payments'

urlpatterns = [
    path('', views.payment_list, name='payment_list'),
    path('<int:pk>/', views.payment_detail, name='payment_detail'),
    path('initiate/<int:session_id>/', views.initiate_payment, name='initiate_payment'),
    path('success/', views.payment_success, name='payment_success'),
    path('failed/', views.payment_failed, name='payment_failed'),
    path('cancel/', views.payment_cancel, name='payment_cancel'),
    path('refund/<int:payment_id>/', views.request_refund, name='request_refund'),
    path('earnings/', views.earnings, name='earnings'),
    path('payouts/', views.payout_history, name='payout_history'),
    path('payout/request/', views.request_payout, name='request_payout'),
]
