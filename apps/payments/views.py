from django.shortcuts import render
from django.http import HttpResponse
from django.contrib.auth.decorators import login_required


@login_required
def payment_list(request):
    return HttpResponse("Payment History Page - View all your payment transactions")


@login_required
def payment_detail(request, pk):
    return HttpResponse(f"Payment Detail Page - Viewing payment #{pk}")


@login_required
def initiate_payment(request, session_id):
    return HttpResponse(f"Initiate Payment Page - Processing payment for session #{session_id}")


@login_required
def payment_success(request):
    return HttpResponse("Payment Success Page - Your payment was successful!")


@login_required
def payment_failed(request):
    return HttpResponse("Payment Failed Page - Your payment could not be processed")


@login_required
def payment_cancel(request):
    return HttpResponse("Payment Cancelled Page - You cancelled the payment")


@login_required
def request_refund(request, payment_id):
    return HttpResponse(f"Request Refund Page - Request refund for payment #{payment_id}")


@login_required
def earnings(request):
    return HttpResponse("Earnings Page - View your earnings as an instructor")


@login_required
def payout_history(request):
    return HttpResponse("Payout History Page - View your payout history")


@login_required
def request_payout(request):
    return HttpResponse("Request Payout Page - Request withdrawal of your earnings")
