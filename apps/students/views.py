from django.http import HttpResponse, JsonResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.views.decorators.http import require_POST
from django.views.decorators.csrf import csrf_exempt
from django.conf import settings
from django.utils import timezone
from datetime import date, datetime
from decimal import Decimal
import stripe
import json
from django.db.models import Q, F, Sum
from datetime import timedelta
from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.core.files.storage import default_storage
from apps.admins.decorators import student_required

from apps.instructors.models import Session, Booking, DiscountCoupon, Availability, Review, PlatformSettings
from apps.users.models import AccountDeletionLog, SupportTicket
from apps.students.utils import send_booking_confirmation_email, send_instructor_notification_email

stripe.api_key = settings.STRIPE_SECRET_KEY


@student_required
def dashboard(request):
    user = request.user
    
    all_bookings = Booking.objects.filter(student=user)
    
    total_bookings = all_bookings.count()
    
    upcoming_bookings_count = all_bookings.filter(
        status__in=['pending', 'confirmed'],
        scheduled_date__gte=timezone.now().date()
    ).count()
    
    completed_bookings = all_bookings.filter(status='completed').count()
    
    total_spent = all_bookings.filter(
        status__in=['confirmed', 'completed']
    ).aggregate(total=Sum('final_amount'))['total'] or 0
    
    upcoming_sessions = all_bookings.filter(
        status__in=['pending', 'confirmed'],
        scheduled_date__gte=timezone.now().date()
    ).select_related('session', 'session__instructor').order_by('scheduled_date', 'scheduled_time')[:6]
    
    recent_bookings = all_bookings.exclude(
        id__in=[booking.id for booking in upcoming_sessions]
    ).select_related('session', 'session__instructor').order_by('-created_at')[:6]
    
    recent_payments = all_bookings.filter(
        status__in=['confirmed', 'completed']
    ).select_related('session', 'session__instructor').order_by('-created_at')[:5]
    
    context = {
        'total_bookings': total_bookings,
        'upcoming_bookings': upcoming_bookings_count,
        'completed_bookings': completed_bookings,
        'total_spent': total_spent,
        'upcoming_sessions': upcoming_sessions,
        'recent_bookings': recent_bookings,
        'recent_payments': recent_payments,
    }
    
    return render(request, 'students/dashboard.html', context)


@student_required
def profile(request):
    user = request.user
    
    age = None
    if hasattr(user, 'date_of_birth') and user.date_of_birth:
        today = date.today()
        age = today.year - user.date_of_birth.year - (
            (today.month, today.day) < (user.date_of_birth.month, user.date_of_birth.day)
        )
    
    context = {
        'user': user,
        'age': age,
    }
    
    return render(request, "students/profile.html", context)


@student_required
def sessions(request):
    user = request.user
    status_filter = request.GET.get('filter', 'all')
    
    all_bookings_qs = Booking.objects.filter(
        student=user
    ).select_related('session', 'session__instructor')
    
    today = timezone.now().date()
    all_count = all_bookings_qs.count()
    upcoming_count = all_bookings_qs.filter(
        status__in=['pending', 'confirmed'],
        scheduled_date__gte=today
    ).count()
    completed_count = all_bookings_qs.filter(status='completed').count()
    cancelled_count = all_bookings_qs.filter(status='cancelled').count()
    
    if status_filter == 'upcoming':
        bookings = all_bookings_qs.filter(
            status__in=['pending', 'confirmed'],
            scheduled_date__gte=today
        ).order_by('scheduled_date', 'scheduled_time')
    elif status_filter == 'completed':
        bookings = all_bookings_qs.filter(
            status='completed'
        ).order_by('-scheduled_date', '-scheduled_time')
    elif status_filter == 'cancelled':
        bookings = all_bookings_qs.filter(
            status='cancelled'
        ).order_by('-scheduled_date', '-scheduled_time')
    else:
        bookings = all_bookings_qs.order_by('-scheduled_date', '-scheduled_time')
    
    paginator = Paginator(bookings, 8)
    page_number = request.GET.get('page')
    bookings_page = paginator.get_page(page_number)
    
    context = {
        'bookings': bookings_page,
        'all_count': all_count,
        'upcoming_count': upcoming_count,
        'completed_count': completed_count,
        'cancelled_count': cancelled_count,
        'status_filter': status_filter,
    }
    
    return render(request, 'students/sessions.html', context)


@student_required
def favorites(request):
    favorite_tutors = []
    
    paginator = Paginator(favorite_tutors, 9)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    
    context = {
        'favorite_tutors': page_obj,
    }
    
    return render(request, "students/favorites.html", context)


@student_required
def reviews(request):
    reviews_list = Review.objects.filter(
        student=request.user
    ).select_related('instructor', 'booking', 'booking__session').order_by('-created_at')
    
    if request.method == 'POST' and 'edit_review' in request.POST:
        review_id = request.POST.get('review_id')
        review = get_object_or_404(Review, id=review_id, student=request.user)
        
        review.rating = request.POST.get('rating')
        review.comment = request.POST.get('comment')
        review.save()
        
        review.instructor.instructor_profile.update_rating()
        
        messages.success(request, 'Review updated successfully!')
        return redirect('students:reviews')
    
    if request.method == 'POST' and 'delete_review' in request.POST:
        review_id = request.POST.get('review_id')
        review = get_object_or_404(Review, id=review_id, student=request.user)
        
        instructor = review.instructor
        review.delete()
        
        instructor.instructor_profile.update_rating()
        
        messages.success(request, 'Review deleted successfully!')
        return redirect('students:reviews')
    
    paginator = Paginator(reviews_list, 10)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    
    context = {
        'reviews': page_obj,
    }
    
    return render(request, "students/reviews.html", context)


@student_required
def payment_history(request):
    user = request.user
    status_filter = request.GET.get('status', '')
    
    bookings = Booking.objects.filter(
        student=user
    ).select_related('session', 'session__instructor', 'coupon').order_by('-created_at')
    
    if status_filter:
        bookings = bookings.filter(status=status_filter)
    
    paginator = Paginator(bookings, 15)
    page_number = request.GET.get('page')
    bookings_page = paginator.get_page(page_number)
    
    context = {
        'bookings': bookings_page,
    }
    
    return render(request, 'students/payment_history.html', context)


@student_required
def student_messages(request):
    messages_list = []
    
    filter_type = request.GET.get('filter', 'all')
    if filter_type == 'unread':
        messages_list = [m for m in messages_list if not m.is_read]
    elif filter_type in ['session', 'payment', 'system']:
        messages_list = [m for m in messages_list if m.message_type == filter_type]
    
    paginator = Paginator(messages_list, 10)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    
    context = {
        'messages': page_obj,
    }
    
    return render(request, "students/messages.html", context)


@student_required
def tickets(request):
    user = request.user
    
    if request.method == 'POST':
        subject = request.POST.get('subject')
        category = request.POST.get('category')
        priority = request.POST.get('priority')
        description = request.POST.get('description')
        attachment = request.FILES.get('attachment')
        
        if subject and category and priority and description:
            SupportTicket.objects.create(
                user=user,
                subject=subject,
                category=category,
                priority=priority,
                description=description,
                attachment=attachment
            )
            messages.success(request, 'Your support ticket has been submitted successfully!')
            return redirect('students:tickets')
        else:
            messages.error(request, 'Please fill in all required fields.')
    
    category_filter = request.GET.get('category', '')
    priority_filter = request.GET.get('priority', '')
    status_filter = request.GET.get('status', '')
    
    tickets_list = SupportTicket.objects.filter(user=user)
    
    if category_filter and category_filter != 'all':
        tickets_list = tickets_list.filter(category=category_filter)
    
    if priority_filter and priority_filter != 'all':
        tickets_list = tickets_list.filter(priority=priority_filter)
    
    if status_filter and status_filter != 'all':
        tickets_list = tickets_list.filter(status=status_filter)
    
    total_tickets = SupportTicket.objects.filter(user=user).count()
    opened_tickets = SupportTicket.objects.filter(user=user, status__in=['opened', 'inprogress']).count()
    closed_tickets = SupportTicket.objects.filter(user=user, status='closed').count()
    
    paginator = Paginator(tickets_list, 10)
    page_number = request.GET.get('page')
    tickets_page = paginator.get_page(page_number)
    
    context = {
        'tickets': tickets_page,
        'total_tickets': total_tickets,
        'opened_tickets': opened_tickets,
        'closed_tickets': closed_tickets,
    }
    
    return render(request, 'students/tickets.html', context)


@student_required
def delete_ticket(request, ticket_id):
    ticket = get_object_or_404(SupportTicket, ticket_id=ticket_id, user=request.user)
    
    if request.method == 'POST':
        ticket.delete()
        messages.success(request, 'Ticket deleted successfully!')
    
    return redirect('students:tickets')


@student_required
def student_settings(request):
    user = request.user
    
    path = request.path
    if 'security' in path:
        active_tab = 'security'
    elif 'notifications' in path:
        active_tab = 'notifications'
    else:
        active_tab = 'profile'
    
    if request.method == 'POST':
        if active_tab == 'profile':
            user.first_name = request.POST.get('first_name', '').strip()
            user.last_name = request.POST.get('last_name', '').strip()
            user.email = request.POST.get('email', '').strip()
            user.phone = request.POST.get('phone', '').strip()
            
            gender_value = request.POST.get('gender', '')
            if gender_value:
                user.gender = int(gender_value)
            
            date_of_birth = request.POST.get('date_of_birth', '')
            if date_of_birth:
                user.date_of_birth = date_of_birth
            
            user.location = request.POST.get('location', '').strip()
            user.bio = request.POST.get('bio', '').strip()
            
            if 'profile_photo' in request.FILES:
                if user.profile_picture:
                    default_storage.delete(user.profile_picture.path)
                user.profile_picture = request.FILES['profile_photo']
            
            user.save()
            messages.success(request, 'Profile updated successfully!')
            return redirect('students:settings')
        
        elif active_tab == 'security':
            current_password = request.POST.get('current_password')
            new_password = request.POST.get('new_password')
            confirm_password = request.POST.get('confirm_password')
            
            if not user.check_password(current_password):
                messages.error(request, 'Current password is incorrect.')
            elif new_password != confirm_password:
                messages.error(request, 'New passwords do not match.')
            elif len(new_password) < 8:
                messages.error(request, 'Password must be at least 8 characters long.')
            else:
                user.set_password(new_password)
                user.save()
                update_session_auth_hash(request, user)
                messages.success(request, 'Password changed successfully!')
                return redirect('students:settings_security')
        
        elif active_tab == 'notifications':
            user.email_session_reminders = 'email_session_reminders' in request.POST
            user.email_payment_updates = 'email_payment_updates' in request.POST
            user.email_new_messages = 'email_new_messages' in request.POST
            user.email_promotions = 'email_promotions' in request.POST
            user.sms_session_reminders = 'sms_session_reminders' in request.POST
            user.sms_urgent_updates = 'sms_urgent_updates' in request.POST
            user.save()
            messages.success(request, 'Notification preferences updated successfully!')
            return redirect('students:settings_notifications')
    
    context = {
        'active_tab': active_tab,
    }
    
    return render(request, "students/settings.html", context)


@student_required
def settings_security(request):
    return student_settings(request)


@student_required
def settings_notifications(request):
    return student_settings(request)


@student_required
@require_POST
def delete_profile_photo(request):
    user = request.user
    if user.profile_picture:
        default_storage.delete(user.profile_picture.path)
        user.profile_picture = None
        user.save()
        return JsonResponse({'success': True})
    return JsonResponse({'success': False, 'error': 'No profile photo to delete'})


@student_required
@require_POST
def toggle_two_factor(request):
    try:
        data = json.loads(request.body)
        enabled = data.get('enabled', False)
        user = request.user
        user.two_factor_enabled = enabled
        user.save()
        return JsonResponse({'success': True})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)})


@student_required
@require_POST
def delete_account(request):
    reason = request.POST.get('reason')
    other_reason = request.POST.get('other_reason', '')
    
    AccountDeletionLog.objects.create(
        user=request.user,
        reason=reason,
        other_reason=other_reason
    )
    
    user = request.user
    user.is_active = False
    user.save()
    
    messages.success(request, 'Your account has been deleted successfully.')
    return redirect('main:home')


@student_required
def booking(request, session_id):
    session = get_object_or_404(Session, id=session_id)
    
    can_book, message = session.can_book()
    if not can_book:
        return render(request, 'students/booking_error.html', {
            'error_message': message,
            'session': session
        })
    
    num_students = int(request.GET.get('num_students', 1))
    
    if num_students < 1:
        num_students = 1
    elif num_students > 10:
        num_students = 10
    
    total_price, discount_percentage, discount_amount, price_per_student = session.get_price_for_group(num_students)
    
    settings_obj = PlatformSettings.get_settings()
    platform_fee_per_student = settings_obj.platform_fee_per_student
    tax_rate = settings_obj.tax_percentage / Decimal('100.00')
    
    platform_fee = platform_fee_per_student * num_students
    tax_amount = total_price * tax_rate
    final_amount = total_price + platform_fee + tax_amount
    
    pricing_breakdown = {
        'num_students': num_students,
        'base_price_per_student': session.base_price,
        'base_total': session.base_price * num_students,
        'group_discount_percentage': discount_percentage,
        'group_discount_amount': discount_amount,
        'subtotal_after_discount': total_price,
        'price_per_student': price_per_student,
        'platform_fee': platform_fee,
        'tax_rate': tax_rate * 100,
        'tax_amount': tax_amount,
        'final_amount': final_amount,
        'total_savings': discount_amount,
    }
    
    has_group_discount = session.group_discount_per_student > 0
    
    availabilities = Availability.objects.filter(
        instructor=session.instructor,
        is_available=True
    ).order_by('day_of_week', 'start_time')
    
    existing_bookings = Booking.objects.filter(
        session__instructor=session.instructor,
        status__in=['confirmed', 'pending']
    ).exclude(
        session=session
    ).select_related('session').values(
        'scheduled_date',
        'scheduled_time',
        'end_time',
        'session__duration'
    )
    
    now = timezone.now()
    current_session_started_bookings = Booking.objects.filter(
        session=session,
        status__in=['confirmed', 'pending']
    ).select_related('session')
    
    current_student_bookings = Booking.objects.filter(
        session=session,
        student=request.user,
        status__in=['confirmed', 'pending']
    ).select_related('session')
    
    booked_slots = {}
    
    for booking in existing_bookings:
        date_str = booking['scheduled_date'].strftime('%Y-%m-%d')
        if date_str not in booked_slots:
            booked_slots[date_str] = []
        booked_slots[date_str].append({
            'start': booking['scheduled_time'],
            'end': booking['end_time']
        })
    
    for booking in current_session_started_bookings:
        booking_datetime = datetime.combine(booking.scheduled_date, booking.scheduled_time)
        if timezone.is_naive(booking_datetime):
            booking_datetime = timezone.make_aware(booking_datetime)
        
        if booking_datetime <= now:
            date_str = booking.scheduled_date.strftime('%Y-%m-%d')
            if date_str not in booked_slots:
                booked_slots[date_str] = []
            booked_slots[date_str].append({
                'start': booking.scheduled_time,
                'end': booking.end_time
            })
    
    for booking in current_student_bookings:
        date_str = booking.scheduled_date.strftime('%Y-%m-%d')
        if date_str not in booked_slots:
            booked_slots[date_str] = []
        booked_slots[date_str].append({
            'start': booking.scheduled_time,
            'end': booking.end_time
        })
    
    availability_dict = {}
    today = timezone.now().date()
    session_duration_minutes = session.duration
    
    for i in range(60):
        check_date = today + timedelta(days=i)
        day_of_week_int = check_date.weekday()
        date_str = check_date.strftime('%Y-%m-%d')
        
        day_availabilities = availabilities.filter(day_of_week=day_of_week_int)
        
        if day_availabilities.exists():
            availability_dict[date_str] = []
            
            for avail in day_availabilities:
                if is_time_slot_available(
                    date_str,
                    avail.start_time,
                    avail.end_time,
                    session_duration_minutes,
                    booked_slots,
                    check_date
                ):
                    availability_dict[date_str].append({
                        'time': avail.start_time.strftime('%H:%M'),
                        'display': avail.start_time.strftime('%I:%M %p'),
                        'id': avail.id
                    })
            
            if not availability_dict[date_str]:
                del availability_dict[date_str]
    
    availability_json = json.dumps(availability_dict)
    
    available_coupons = DiscountCoupon.objects.filter(
        Q(instructors=session.instructor) | Q(instructors__isnull=True),
        is_active=True,
        valid_from__lte=timezone.now(),
        valid_until__gte=timezone.now()
    ).filter(
        Q(max_uses__isnull=True) | Q(used_count__lt=F('max_uses'))
    )[:5]
    
    context = {
        'session': session,
        'num_students': num_students,
        'is_group_booking': num_students > 1,
        'has_group_discount': has_group_discount,
        'pricing_breakdown': pricing_breakdown,
        'available_coupons': available_coupons,
        'availability_json': availability_json,
        'stripe_publishable_key': settings.STRIPE_PUBLISHABLE_KEY,
        'base_price': session.base_price,
        'group_discount': discount_amount,
        'group_discount_percentage': discount_percentage,
        'platform_fee': platform_fee,
        'tax_rate': tax_rate,
        'tax_amount': tax_amount,
        'final_amount': final_amount,
    }
    
    return render(request, "students/booking.html", context)


def is_time_slot_available(date_str, slot_start_time, slot_end_time, session_duration_minutes, booked_slots, check_date=None):
    dummy_date = datetime(2000, 1, 1)
    start_datetime = datetime.combine(dummy_date, slot_start_time)
    new_session_end_datetime = start_datetime + timedelta(minutes=session_duration_minutes)
    new_session_end_time = new_session_end_datetime.time()
    
    if new_session_end_time > slot_end_time:
        return False
    
    if check_date:
        now = timezone.now()
        slot_datetime = datetime.combine(check_date, slot_start_time)
        if timezone.is_naive(slot_datetime):
            slot_datetime = timezone.make_aware(slot_datetime)
        
        if slot_datetime < now:
            return False
    
    if date_str in booked_slots:
        for booked in booked_slots[date_str]:
            booked_start = booked['start']
            booked_end = booked['end']
            
            if (slot_start_time < booked_end and new_session_end_time > booked_start):
                return False
    
    return True


def get_available_time_slots(instructor, date, session_duration_minutes, exclude_session=None, exclude_student=None):
    day_of_week = date.weekday()
    
    availabilities = Availability.objects.filter(
        instructor=instructor,
        day_of_week=day_of_week,
        is_available=True
    ).order_by('start_time')
    
    if not availabilities.exists():
        return []
    
    bookings_query = Booking.objects.filter(
        session__instructor=instructor,
        scheduled_date=date,
        status__in=['confirmed', 'pending']
    )
    
    if exclude_session:
        now = timezone.now()
        
        other_session_bookings = bookings_query.exclude(session=exclude_session)
        
        same_session_bookings = bookings_query.filter(session=exclude_session)
        started_bookings = []
        
        for booking in same_session_bookings:
            booking_datetime = datetime.combine(booking.scheduled_date, booking.scheduled_time)
            if timezone.is_naive(booking_datetime):
                booking_datetime = timezone.make_aware(booking_datetime)
            
            if booking_datetime <= now:
                started_bookings.append(booking)
        
        existing_bookings = list(other_session_bookings.values('scheduled_time', 'end_time'))
        existing_bookings.extend([
            {'scheduled_time': b.scheduled_time, 'end_time': b.end_time}
            for b in started_bookings
        ])
        
        if exclude_student:
            student_bookings = bookings_query.filter(
                session=exclude_session,
                student=exclude_student
            ).values('scheduled_time', 'end_time')
            existing_bookings.extend(list(student_bookings))
    else:
        existing_bookings = bookings_query.values('scheduled_time', 'end_time')
    
    booked_slots = {
        date.strftime('%Y-%m-%d'): [
            {'start': b['scheduled_time'], 'end': b['end_time']}
            for b in existing_bookings
        ]
    }
    
    available_slots = []
    date_str = date.strftime('%Y-%m-%d')
    
    for avail in availabilities:
        if is_time_slot_available(
            date_str,
            avail.start_time,
            avail.end_time,
            session_duration_minutes,
            booked_slots,
            date
        ):
            available_slots.append({
                'time': avail.start_time.strftime('%H:%M'),
                'display': avail.start_time.strftime('%I:%M %p'),
                'id': avail.id
            })
    
    return available_slots


@student_required
@require_POST
def complete_booking(request):
    try:
        data = json.loads(request.body)
        payment_intent_id = data.get('payment_intent_id')
        session_id = data.get('session_id')
        num_students = int(data.get('num_students', 1))
        additional_students = data.get('additional_students', [])
        coupon_code = data.get('coupon_code', '')
        notes = data.get('notes', '')
        first_name = data.get('first_name', '')
        last_name = data.get('last_name', '')
        email = data.get('email', '')
        phone = data.get('phone', '')
        selected_date = data.get('selected_date')
        selected_time = data.get('selected_time')
        
        if not selected_date or not selected_time:
            return JsonResponse({
                'success': False,
                'message': 'Date and time are required'
            }, status=400)
        
        session = get_object_or_404(Session, id=session_id)
        
        can_book, message = session.can_book()
        if not can_book:
            return JsonResponse({
                'success': False,
                'message': message
            }, status=400)
        
        booking_datetime = datetime.strptime(f"{selected_date} {selected_time}", "%Y-%m-%d %H:%M")
        booking_datetime = timezone.make_aware(booking_datetime)
        
        existing_booking = Booking.objects.filter(
            session=session,
            student=request.user,
            scheduled_date=booking_datetime.date(),
            scheduled_time=booking_datetime.time(),
            status__in=['confirmed', 'pending']
        ).exists()
        
        if existing_booking:
            return JsonResponse({
                'success': False,
                'message': 'You have already booked this session at this time'
            }, status=400)
        
        intent = stripe.PaymentIntent.retrieve(payment_intent_id)
        
        if intent.status != 'succeeded':
            return JsonResponse({
                'success': False,
                'message': 'Payment not completed'
            }, status=400)
        
        total_price, discount_percentage, discount_amount, price_per_student = session.get_price_for_group(num_students)
        
        base_total = session.base_price * num_students
        group_discount = discount_amount
        subtotal_after_group_discount = total_price
        
        settings_obj = PlatformSettings.get_settings()
        platform_fee = settings_obj.platform_fee_per_student * num_students
        tax_rate = settings_obj.tax_percentage / Decimal('100.00')
        tax_amount = total_price * tax_rate
        
        coupon_discount = Decimal('0.00')
        coupon = None
        
        if coupon_code:
            try:
                coupon = DiscountCoupon.objects.get(code=coupon_code)
                is_valid, msg = coupon.is_valid()
                
                if is_valid:
                    if not coupon.instructors.exists() or session.instructor in coupon.instructors.all():
                        if total_price >= coupon.min_amount:
                            if coupon.discount_type == 'percentage':
                                coupon_discount = (total_price * coupon.discount_value) / Decimal('100.00')
                            else:
                                coupon_discount = min(coupon.discount_value, total_price)
                            
                            coupon.used_count += 1
                            coupon.save()
            except DiscountCoupon.DoesNotExist:
                pass
        
        subtotal_after_coupon = total_price - coupon_discount
        final_amount = subtotal_after_coupon + platform_fee + tax_amount
        
        stripe_charge_id = ''
        if hasattr(intent, 'charges') and intent.charges and hasattr(intent.charges, 'data'):
            if len(intent.charges.data) > 0:
                stripe_charge_id = intent.charges.data[0].id
        
        if not stripe_charge_id and hasattr(intent, 'latest_charge'):
            stripe_charge_id = intent.latest_charge if intent.latest_charge else ''
        
        booking = Booking.objects.create(
            student=request.user,
            session=session,
            num_students=num_students,
            additional_students_info={'students': additional_students} if additional_students else {},
            student_first_name=first_name,
            student_last_name=last_name,
            student_email=email,
            student_phone=phone,
            scheduled_date=booking_datetime.date(),
            scheduled_time=booking_datetime.time(),
            base_price=session.base_price,
            base_total=base_total,
            group_discount_percentage=discount_percentage,
            group_discount_amount=group_discount,
            subtotal_after_group_discount=subtotal_after_group_discount,
            coupon=coupon,
            coupon_discount=coupon_discount,
            platform_fee=platform_fee,
            tax_amount=tax_amount,
            final_amount=final_amount,
            payment_status='completed',
            payment_method='card',
            stripe_payment_intent_id=payment_intent_id,
            stripe_charge_id=stripe_charge_id,
            paid_at=timezone.now(),
            notes=notes,
            status='confirmed'
        )
        
        return JsonResponse({
            'success': True,
            'booking_id': booking.booking_id,
            'redirect_url': f'/booking/success/{booking.booking_id}/'
        })
        
    except Exception as e:
        import traceback
        print(traceback.format_exc())
        return JsonResponse({
            'success': False,
            'message': str(e)
        }, status=400)

@student_required
def booking_success(request, booking_id):
    booking = get_object_or_404(
        Booking.objects.select_related('session', 'session__instructor'),
        booking_id=booking_id,
        student=request.user
    )
    
    email_sent, email_message = send_booking_confirmation_email(booking, request)
    
    if email_sent:
        messages.success(request, f'Booking confirmed! {email_message}')
    else:
        messages.warning(request, f'Booking confirmed but email notification failed: {email_message}')
    
    # send_instructor_notification_email(booking, request)
    
    return redirect('students:booking_detail', booking_id=booking_id)


@student_required
def update_booking_price(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'Invalid request method'}, status=400)
    
    try:
        session_id = request.POST.get('session_id')
        num_students = int(request.POST.get('num_students', 1))
        coupon_code = request.POST.get('coupon_code', '').strip()
        
        if not session_id:
            return JsonResponse({'error': 'Session ID required'}, status=400)
        
        if num_students < 1:
            num_students = 1
        elif num_students > 10:
            return JsonResponse({'error': 'Maximum 10 students allowed'}, status=400)
        
        session = get_object_or_404(Session, id=session_id)
        
        total_price, discount_percentage, discount_amount, price_per_student = session.get_price_for_group(num_students)
        
        settings_obj = PlatformSettings.get_settings()
        platform_fee_per_student = settings_obj.platform_fee_per_student
        platform_fee = platform_fee_per_student * num_students
        tax_rate = settings_obj.tax_percentage / Decimal('100.00')
        tax_amount = total_price * tax_rate
        
        coupon_discount = Decimal('0.00')
        coupon_valid = False
        coupon_message = ''
        
        if coupon_code:
            try:
                coupon = DiscountCoupon.objects.get(code=coupon_code)
                is_valid, message = coupon.is_valid()
                
                if is_valid:
                    if coupon.instructors.exists() and session.instructor not in coupon.instructors.all():
                        coupon_message = 'This coupon is not valid for this instructor'
                    else:
                        if coupon.discount_type == 'percentage':
                            coupon_discount = (total_price * coupon.discount_value) / Decimal('100.00')
                        else:
                            coupon_discount = min(coupon.discount_value, total_price)
                        
                        if total_price < coupon.min_amount:
                            coupon_message = f'Minimum amount ${coupon.min_amount} required for this coupon'
                            coupon_discount = Decimal('0.00')
                        else:
                            coupon_valid = True
                            coupon_message = f'Coupon applied: {coupon.code}'
                else:
                    coupon_message = message
            except DiscountCoupon.DoesNotExist:
                coupon_message = 'Invalid coupon code'
        
        subtotal_after_coupon = total_price - coupon_discount
        final_amount = subtotal_after_coupon + platform_fee + tax_amount
        
        base_total = session.base_price * num_students
        total_savings = discount_amount + coupon_discount
        
        response_data = {
            'success': True,
            'num_students': num_students,
            'is_group_booking': num_students > 1,
            'base_price_per_student': float(session.base_price),
            'base_total': float(base_total),
            'group_discount_percentage': float(discount_percentage),
            'group_discount_amount': float(discount_amount),
            'subtotal_after_group_discount': float(total_price),
            'price_per_student': float(price_per_student),
            'coupon_discount': float(coupon_discount),
            'coupon_valid': coupon_valid,
            'coupon_message': coupon_message,
            'subtotal_after_coupon': float(subtotal_after_coupon),
            'platform_fee': float(platform_fee),
            'tax_amount': float(tax_amount),
            'tax_rate': float(tax_rate * 100),
            'final_amount': float(final_amount),
            'total_savings': float(total_savings),
            'savings_per_student': float(session.base_price - price_per_student),
        }
        
        return JsonResponse(response_data)
        
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)


@student_required
def validate_coupon(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'Invalid request method'}, status=400)
    
    try:
        coupon_code = request.POST.get('coupon_code', '').strip()
        session_id = request.POST.get('session_id')
        
        if not coupon_code:
            return JsonResponse({'valid': False, 'message': 'Please enter a coupon code'})
        
        if not session_id:
            return JsonResponse({'valid': False, 'message': 'Session ID required'})
        
        session = get_object_or_404(Session, id=session_id)
        
        try:
            coupon = DiscountCoupon.objects.get(code=coupon_code)
            is_valid, message = coupon.is_valid()
            
            if not is_valid:
                return JsonResponse({'valid': False, 'message': message})
            
            if coupon.instructors.exists() and session.instructor not in coupon.instructors.all():
                return JsonResponse({
                    'valid': False,
                    'message': 'This coupon is not valid for this instructor'
                })
            
            return JsonResponse({
                'valid': True,
                'message': 'Coupon is valid!',
                'discount_type': coupon.discount_type,
                'discount_value': float(coupon.discount_value),
                'min_amount': float(coupon.min_amount),
                'code': coupon.code,
            })
            
        except DiscountCoupon.DoesNotExist:
            return JsonResponse({'valid': False, 'message': 'Invalid coupon code'})
        
    except Exception as e:
        return JsonResponse({'valid': False, 'message': str(e)}, status=500)


@student_required
@require_POST
def create_payment_intent(request):
    try:
        data = json.loads(request.body)
        session_id = data.get('session_id')
        num_students = int(data.get('num_students', 1))
        coupon_code = data.get('coupon_code', '')
        selected_date = data.get('selected_date')
        selected_time = data.get('selected_time')
        
        if not selected_date or not selected_time:
            return JsonResponse({'error': 'Date and time are required'}, status=400)
        
        session = get_object_or_404(Session, id=session_id)
        
        can_book, message = session.can_book()
        if not can_book:
            return JsonResponse({'error': message}, status=400)
        
        total_price, discount_percentage, discount_amount, price_per_student = session.get_price_for_group(num_students)
        
        settings_obj = PlatformSettings.get_settings()
        platform_fee = settings_obj.platform_fee_per_student * num_students
        tax_rate = settings_obj.tax_percentage / Decimal('100.00')
        tax_amount = total_price * tax_rate
        
        coupon_discount = Decimal('0.00')
        if coupon_code:
            try:
                coupon = DiscountCoupon.objects.get(code=coupon_code)
                is_valid, msg = coupon.is_valid()
                
                if is_valid:
                    if not coupon.instructors.exists() or session.instructor in coupon.instructors.all():
                        if total_price >= coupon.min_amount:
                            if coupon.discount_type == 'percentage':
                                coupon_discount = (total_price * coupon.discount_value) / Decimal('100.00')
                            else:
                                coupon_discount = min(coupon.discount_value, total_price)
            except DiscountCoupon.DoesNotExist:
                pass
        
        subtotal_after_coupon = total_price - coupon_discount
        final_amount = subtotal_after_coupon + platform_fee + tax_amount
        
        amount_cents = int(final_amount * 100)
        
        intent = stripe.PaymentIntent.create(
            amount=amount_cents,
            currency='usd',
            metadata={
                'session_id': session_id,
                'student_id': request.user.id,
                'num_students': num_students,
                'coupon_code': coupon_code,
                'selected_date': selected_date,
                'selected_time': selected_time
            }
        )
        
        return JsonResponse({
            'client_secret': intent.client_secret,
            'amount': float(final_amount)
        })
        
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=400)


@student_required
@require_POST
def complete_booking(request):
    try:
        data = json.loads(request.body)
        payment_intent_id = data.get('payment_intent_id')
        session_id = data.get('session_id')
        num_students = int(data.get('num_students', 1))
        additional_students = data.get('additional_students', [])
        coupon_code = data.get('coupon_code', '')
        notes = data.get('notes', '')
        first_name = data.get('first_name', '')
        last_name = data.get('last_name', '')
        email = data.get('email', '')
        phone = data.get('phone', '')
        selected_date = data.get('selected_date')
        selected_time = data.get('selected_time')
        
        if not selected_date or not selected_time:
            return JsonResponse({
                'success': False,
                'message': 'Date and time are required'
            }, status=400)
        
        session = get_object_or_404(Session, id=session_id)
        
        can_book, message = session.can_book()
        if not can_book:
            return JsonResponse({
                'success': False,
                'message': message
            }, status=400)
        
        intent = stripe.PaymentIntent.retrieve(payment_intent_id)
        
        if intent.status != 'succeeded':
            return JsonResponse({
                'success': False,
                'message': 'Payment not completed'
            }, status=400)
        
        total_price, discount_percentage, discount_amount, price_per_student = session.get_price_for_group(num_students)
        
        base_total = session.base_price * num_students
        group_discount = discount_amount
        subtotal_after_group_discount = total_price
        
        settings_obj = PlatformSettings.get_settings()
        platform_fee = settings_obj.platform_fee_per_student * num_students
        tax_rate = settings_obj.tax_percentage / Decimal('100.00')
        tax_amount = total_price * tax_rate
        
        coupon_discount = Decimal('0.00')
        coupon = None
        
        if coupon_code:
            try:
                coupon = DiscountCoupon.objects.get(code=coupon_code)
                is_valid, msg = coupon.is_valid()
                
                if is_valid:
                    if not coupon.instructors.exists() or session.instructor in coupon.instructors.all():
                        if total_price >= coupon.min_amount:
                            if coupon.discount_type == 'percentage':
                                coupon_discount = (total_price * coupon.discount_value) / Decimal('100.00')
                            else:
                                coupon_discount = min(coupon.discount_value, total_price)
                            
                            coupon.used_count += 1
                            coupon.save()
            except DiscountCoupon.DoesNotExist:
                pass
        
        subtotal_after_coupon = total_price - coupon_discount
        final_amount = subtotal_after_coupon + platform_fee + tax_amount
        
        booking_datetime = datetime.strptime(f"{selected_date} {selected_time}", "%Y-%m-%d %H:%M")
        booking_datetime = timezone.make_aware(booking_datetime)
        
        stripe_charge_id = ''
        if hasattr(intent, 'charges') and intent.charges and hasattr(intent.charges, 'data'):
            if len(intent.charges.data) > 0:
                stripe_charge_id = intent.charges.data[0].id
        
        if not stripe_charge_id and hasattr(intent, 'latest_charge'):
            stripe_charge_id = intent.latest_charge if intent.latest_charge else ''
        
        booking = Booking.objects.create(
            student=request.user,
            session=session,
            num_students=num_students,
            additional_students_info={'students': additional_students} if additional_students else {},
            student_first_name=first_name,
            student_last_name=last_name,
            student_email=email,
            student_phone=phone,
            scheduled_date=booking_datetime.date(),
            scheduled_time=booking_datetime.time(),
            base_price=session.base_price,
            base_total=base_total,
            group_discount_percentage=discount_percentage,
            group_discount_amount=group_discount,
            subtotal_after_group_discount=subtotal_after_group_discount,
            coupon=coupon,
            coupon_discount=coupon_discount,
            platform_fee=platform_fee,
            tax_amount=tax_amount,
            final_amount=final_amount,
            payment_status='completed',
            payment_method='card',
            stripe_payment_intent_id=payment_intent_id,
            stripe_charge_id=stripe_charge_id,
            paid_at=timezone.now(),
            notes=notes,
            status='confirmed'
        )
        
        return JsonResponse({
            'success': True,
            'booking_id': booking.booking_id,
            'redirect_url': f'/booking/success/{booking.booking_id}/'
        })
        
    except Exception as e:
        import traceback
        print(traceback.format_exc())
        return JsonResponse({
            'success': False,
            'message': str(e)
        }, status=400)


@student_required
def booking_detail(request, booking_id):
    booking = get_object_or_404(
        Booking.objects.select_related('session', 'session__instructor', 'student'),
        booking_id=booking_id,
        student=request.user
    )
    
    try:
        review = Review.objects.get(booking=booking, student=request.user)
    except Review.DoesNotExist:
        review = None
    
    if request.method == 'POST' and 'submit_review' in request.POST:
        if booking.status != 'completed':
            messages.error(request, 'You can only review completed sessions.')
            return redirect('students:booking_detail', booking_id=booking_id)
        
        if review:
            messages.warning(request, 'You have already reviewed this session.')
            return redirect('students:booking_detail', booking_id=booking_id)
        
        rating = request.POST.get('rating')
        comment = request.POST.get('comment')
        
        if not rating or not comment:
            messages.error(request, 'Please provide both rating and comment.')
            return redirect('students:booking_detail', booking_id=booking_id)
        
        Review.objects.create(
            booking=booking,
            student=request.user,
            instructor=booking.session.instructor,
            rating=int(rating),
            comment=comment,
            is_approved=True
        )
        
        booking.session.instructor.instructor_profile.update_rating()
        
        messages.success(request, 'Thank you for your review!')
        return redirect('students:booking_detail', booking_id=booking_id)
    
    pricing = booking.get_pricing_breakdown()
    
    context = {
        'booking': booking,
        'review': review,
        'pricing': pricing,
        'can_review': booking.status == 'completed' and not review,
    }
    
    return render(request, 'students/booking_detail.html', context)
