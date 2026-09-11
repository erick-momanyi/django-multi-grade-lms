from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.contrib.auth.decorators import login_required
from apps.users.decorators import student_required
from django.core.paginator import Paginator
from django.views.decorators.http import require_POST
from django.views.decorators.csrf import csrf_exempt
from django.conf import settings
from django.utils import timezone
from datetime import date, datetime, time
from decimal import Decimal
import stripe
import json
from django.db.models import Q, F, Sum, Count
from datetime import timedelta
from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.core.files.storage import default_storage

from apps.instructors.models import Session, Booking, Availability, Review, InstructorProfile
from apps.admins.models import PlatformSettings, DiscountCoupon, Announcement, AnnouncementRead
from apps.users.models import AccountDeletionLog, SupportTicket
from apps.students.utils import send_booking_confirmation_email, send_instructor_notification_email
from apps.dashboard_calendar import build_month, month_bounds, requested_month
from apps.session_search import search_sessions
from apps.instructor_directory import instructor_directory
from apps.calendar_links import build_ics, ics_filename, provider_links

stripe.api_key = settings.STRIPE_SECRET_KEY


@login_required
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
    ).select_related('session', 'session__instructor', 'session__subject').order_by('scheduled_date', 'scheduled_time')[:6]
    
    recent_bookings = all_bookings.exclude(
        id__in=[booking.id for booking in upcoming_sessions]
    ).select_related('session', 'session__instructor', 'session__subject').order_by('-created_at')[:6]
    
    recent_payments = all_bookings.filter(
        status__in=['confirmed', 'completed']
    ).select_related('session', 'session__instructor', 'session__subject').order_by('-created_at')[:5]
    
    # Calendar: the days this month the student has a session
    cal_year, cal_month = requested_month(request)
    _m_start, _m_end = month_bounds(cal_year, cal_month)
    _counts = {}
    for _b in all_bookings.filter(
        scheduled_date__gte=_m_start, scheduled_date__lt=_m_end
    ).exclude(status='cancelled').only('scheduled_date'):
        _counts[_b.scheduled_date] = _counts.get(_b.scheduled_date, 0) + 1

    dashboard_calendar = build_month(cal_year, cal_month, _counts)
    agenda = [{
        'date': _b.scheduled_date,
        'title': _b.session.title,
        'tag': _b.session.subject.name if _b.session.subject else _b.get_session_type_display(),
        'tone': ['violet', 'rose', 'amber', 'mint', 'sky'][_i % 5],
        'meta': _b.scheduled_time.strftime('%I:%M %p').lstrip('0'),
        'url': reverse('students:booking_detail', args=[_b.booking_id]),
    } for _i, _b in enumerate(upcoming_sessions[:5])]

    context = {
        'total_bookings': total_bookings,
        'upcoming_bookings': upcoming_bookings_count,
        'completed_bookings': completed_bookings,
        'total_spent': total_spent,
        'upcoming_sessions': upcoming_sessions,
        'recent_bookings': recent_bookings,
        'recent_payments': recent_payments,
        'dashboard_calendar': dashboard_calendar,
        'agenda': agenda,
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
    
    total_bookings = Booking.objects.filter(student=user).count()
    completed_sessions = Booking.objects.filter(student=user, status='completed').count()
    total_spent = Booking.objects.filter(
        student=user,
        status__in=['confirmed', 'completed']
    ).aggregate(total=Sum('final_amount'))['total'] or 0
    
    context = {
        'user': user,
        'age': age,
        'total_bookings': total_bookings,
        'completed_sessions': completed_sessions,
        'total_spent': total_spent,
    }
    
    return render(request, "students/profile.html", context)


@student_required
def sessions(request):
    user = request.user
    status_filter = request.GET.get('filter', 'all')
    
    all_bookings_qs = Booking.objects.filter(
        student=user
    ).select_related('session', 'session__instructor', 'session__subject')
    
    today = timezone.now().date()
    all_count = all_bookings_qs.count()
    upcoming_count = all_bookings_qs.filter(
        status__in=['pending', 'confirmed'],
        scheduled_date__gte=today
    ).count()
    completed_count = all_bookings_qs.filter(status='completed').count()
    cancelled_count = all_bookings_qs.filter(status='cancelled').count()
    
    # A day picked from the calendar. Parsed as well as kept as a string, so
    # the calendar can mark the chosen cell.
    date_filter = request.GET.get('date') or ''
    try:
        selected_date = datetime.strptime(date_filter, '%Y-%m-%d').date() if date_filter else None
    except ValueError:
        date_filter, selected_date = '', None

    if date_filter:
        bookings = all_bookings_qs.filter(
            scheduled_date=date_filter
        ).order_by('scheduled_time')
    elif status_filter == 'upcoming':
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

    # The next few sessions, surfaced above the table so they are not buried
    # somewhere on page three of everything ever booked.
    upcoming = list(
        all_bookings_qs.filter(
            status__in=['pending', 'confirmed'],
            scheduled_date__gte=today,
        ).order_by('scheduled_date', 'scheduled_time')[:3]
    )
    tones = ['violet', 'rose', 'amber', 'mint', 'sky']
    for index, item in enumerate(upcoming):
        item.tone = tones[index % len(tones)]
        item.days_away = (item.scheduled_date - today).days

    # Month grid: every day this student has something on, so a date can be
    # clicked to filter the list below without leaving the page.
    cal_year, cal_month = requested_month(request)
    month_start, month_end = month_bounds(cal_year, cal_month)
    counts = {}
    # values_list rather than .only(): this queryset carries select_related, and
    # deferring a field that is also traversed is an error.
    for scheduled in all_bookings_qs.filter(
        scheduled_date__gte=month_start, scheduled_date__lt=month_end
    ).exclude(status='cancelled').values_list('scheduled_date', flat=True):
        counts[scheduled] = counts.get(scheduled, 0) + 1

    context = {
        'bookings': bookings_page,
        'all_count': all_count,
        'upcoming_count': upcoming_count,
        'completed_count': completed_count,
        'cancelled_count': cancelled_count,
        'status_filter': status_filter,
        'upcoming': upcoming,
        'date_filter': date_filter,
        'selected_date': selected_date,
        'dashboard_calendar': build_month(cal_year, cal_month, counts),
    }

    return render(request, 'students/sessions.html', context)

@login_required
@student_required
def browse(request):
    """The session catalogue, rendered inside the student console."""
    context = search_sessions(request)
    context['booked_session_ids'] = set(
        Booking.objects.filter(
            student=request.user, status__in=['pending', 'confirmed']
        ).values_list('session_id', flat=True)
    )
    return render(request, 'students/browse.html', context)


@login_required
@student_required
def instructors(request):
    """The instructor directory, read from inside the student console."""
    context = instructor_directory(request)
    return render(request, 'students/instructors.html', context)


@login_required
@student_required
def instructor_detail(request, instructor_id):
    """One instructor and what they teach, inside the console."""
    profile = get_object_or_404(
        InstructorProfile.objects.select_related('user'),
        user_id=instructor_id,
        is_approved=True,
        user__is_active=True,
    )
    instructor = profile.user

    sessions = Session.objects.filter(
        instructor=instructor, status='active'
    ).select_related('subject').order_by('-created_at')

    booked = Booking.objects.filter(
        session__instructor=instructor, status__in=['confirmed', 'completed']
    )

    reviews = Review.objects.filter(
        instructor=instructor, is_approved=True
    ).select_related('student').order_by('-created_at')[:8]

    context = {
        'profile': profile,
        'instructor': instructor,
        'sessions': sessions,
        'languages_list': profile.get_languages_list(),
        'bookings_count': booked.count(),
        'students_count': booked.values('student').distinct().count(),
        'sessions_count': sessions.count(),
        'reviews': reviews,
        'total_reviews': Review.objects.filter(
            instructor=instructor, is_approved=True).count(),
        'availability_slots': Availability.objects.filter(
            instructor=instructor, is_available=True
        ).order_by('day_of_week', 'start_time'),
        'my_bookings_count': Booking.objects.filter(
            student=request.user, session__instructor=instructor
        ).count(),
    }
    return render(request, 'students/instructor_detail.html', context)



@login_required
@student_required
def session_detail(request, session_id):
    """A single session, read inside the console rather than on the public site."""
    session = get_object_or_404(
        Session.objects.select_related(
            'instructor', 'instructor__instructor_profile', 'subject'
        ),
        id=session_id,
        status='active',
    )

    try:
        instructor_profile = session.instructor.instructor_profile
    except AttributeError:
        instructor_profile = None

    session.can_book_status, session.can_book_message = session.can_book()

    reviews = Review.objects.filter(
        instructor=session.instructor, is_approved=True
    ).select_related('student').order_by('-created_at')[:6]

    other_sessions = Session.objects.filter(
        instructor=session.instructor, status='active'
    ).exclude(id=session.id).select_related('subject').order_by('-created_at')[:4]

    stats = Booking.objects.filter(
        session=session, status__in=['confirmed', 'completed']
    ).aggregate(total_bookings=Count('id'), total_students=Sum('num_students'))

    availability = Availability.objects.filter(
        instructor=session.instructor, is_available=True
    ).order_by('day_of_week', 'start_time')

    my_bookings = Booking.objects.filter(
        session=session, student=request.user
    ).order_by('-scheduled_date', '-scheduled_time')

    context = {
        'session': session,
        'instructor_profile': instructor_profile,
        'session_types_list': session.get_session_types(),
        'reviews': reviews,
        'total_reviews': Review.objects.filter(
            instructor=session.instructor, is_approved=True
        ).count(),
        'other_sessions': other_sessions,
        'stats': stats,
        'availability_slots': availability,
        'my_bookings': my_bookings,
        'user_has_booked': my_bookings.filter(status__in=['pending', 'confirmed']).exists(),
        'has_group_discount': bool(
            session.subject and session.subject.group_discount_per_student > 0
        ),
    }
    return render(request, 'students/session_detail.html', context)


@login_required
def booking_ics(request, booking_id):
    """Serve one booking as a calendar file.

    Any participant may fetch it: the student who booked, anyone listed on the
    booking, or the instructor teaching it.
    """
    booking = get_object_or_404(
        Booking.objects.select_related('session', 'session__instructor', 'session__subject'),
        booking_id=booking_id,
    )

    allowed = {booking.student_id, booking.session.instructor_id}
    emails = {booking.student_email}
    for extra in (booking.additional_students_info or {}).get('students', []):
        if extra.get('email'):
            emails.add(extra['email'])

    if request.user.id not in allowed and request.user.email not in emails:
        raise Http404

    booking_url = request.build_absolute_uri(
        reverse('students:booking_detail', args=[booking.booking_id])
    )
    method = 'CANCEL' if booking.status == 'cancelled' else 'PUBLISH'
    body = build_ics(
        booking,
        booking_url=booking_url,
        organiser_email=settings.EMAIL_HOST_USER,
        method=method,
    )

    response = HttpResponse(body, content_type='text/calendar; charset=utf-8')
    response['Content-Disposition'] = 'attachment; filename="%s"' % ics_filename(booking)
    return response




@student_required
def reviews(request):
    reviews_list = Review.objects.filter(
        student=request.user
    ).select_related('instructor', 'booking', 'booking__session', 'booking__session__subject').order_by('-created_at')
    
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
    ).select_related('session', 'session__instructor', 'session__subject', 'coupon').order_by('-created_at')
    
    if status_filter:
        bookings = bookings.filter(status=status_filter)
    
    total_spent = bookings.filter(
        status__in=['confirmed', 'completed']
    ).aggregate(total=Sum('final_amount'))['total'] or 0
    
    paginator = Paginator(bookings, 15)
    page_number = request.GET.get('page')
    bookings_page = paginator.get_page(page_number)
    
    context = {
        'bookings': bookings_page,
        'total_spent': total_spent,
        'status_filter': status_filter,
    }
    
    return render(request, 'students/payment_history.html', context)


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
    
    tickets_list = SupportTicket.objects.filter(user=user).order_by('-created_at')
    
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
        'category_filter': category_filter,
        'priority_filter': priority_filter,
        'status_filter': status_filter,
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
def debug_availability(request, session_id):
    session = get_object_or_404(Session, id=session_id)
    
    availabilities = Availability.objects.filter(
        instructor=session.instructor,
        is_available=True
    ).order_by('day_of_week', 'start_time')
    
    debug_info = {
        'instructor': session.instructor.get_full_name,
        'availability_slots': []
    }
    
    for avail in availabilities:
        debug_info['availability_slots'].append({
            'day_of_week_int': avail.day_of_week,
            'day_name': avail.get_day_of_week_display(),
            'start_time': avail.start_time.strftime('%H:%M'),
            'end_time': avail.end_time.strftime('%H:%M'),
        })
    
    today = timezone.now().date()
    debug_info['next_7_days'] = []
    
    for i in range(7):
        check_date = today + timedelta(days=i)
        day_of_week_int = check_date.weekday()
        
        debug_info['next_7_days'].append({
            'date': check_date.strftime('%Y-%m-%d'),
            'day_name': check_date.strftime('%A'),
            'weekday_int': day_of_week_int,
            'has_availability': availabilities.filter(day_of_week=day_of_week_int).exists()
        })
    
    return JsonResponse(debug_info, json_dumps_params={'indent': 2})

@student_required
def get_booked_sessions(request):
    try:
        selected_date = request.GET.get('date')
        session_id = request.GET.get('session_id')
        
        if not selected_date or not session_id:
            return JsonResponse({'error': 'Missing parameters'}, status=400)
        
        session = get_object_or_404(Session, id=session_id)
        date_obj = datetime.strptime(selected_date, '%Y-%m-%d').date()
        
        bookings = Booking.objects.filter(
            session=session,
            scheduled_date=date_obj,
            status__in=['confirmed', 'pending']
        ).select_related('session', 'student').order_by('scheduled_time')
        
        booked_sessions = []
        for booking in bookings:
            is_own_booking = booking.student.id == request.user.id
            can_join = not is_own_booking
            
            booked_sessions.append({
                'id': booking.id,
                'session_title': booking.session.title,
                'start_time': booking.scheduled_time.strftime('%H:%M'),
                'end_time': booking.end_time.strftime('%H:%M'),
                'duration_hours': float(booking.duration_hours),
                'num_students': booking.num_students,
                'student_name': booking.student.get_full_name,
                'is_current_user': is_own_booking,
                'can_join': can_join
            })
        
        return JsonResponse({
            'success': True,
            'booked_sessions': booked_sessions
        })
        
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)


@student_required
def booking_success(request, booking_id):
    booking = get_object_or_404(
        Booking.objects.select_related('session', 'session__instructor', 'session__subject'),
        booking_id=booking_id,
        student=request.user
    )
    
    email_sent, email_message = send_booking_confirmation_email(booking, request)
    
    if email_sent:
        messages.success(request, f'Booking confirmed! {email_message}')
    else:
        messages.warning(request, f'Booking confirmed but email notification failed: {email_message}')
    
    return redirect('students:booking_detail', booking_id=booking_id)

@student_required
def booking(request, session_id):
    session = get_object_or_404(Session.objects.select_related('instructor', 'subject'), id=session_id)
    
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
    
    session_types_list = session.get_session_types()
    session_type = request.GET.get('session_type', session_types_list[0] if session_types_list else 'virtual')
    
    if session_type not in session_types_list:
        session_type = session_types_list[0] if session_types_list else 'virtual'
    
    availabilities = Availability.objects.filter(
        instructor=session.instructor,
        is_available=True
    ).order_by('day_of_week', 'start_time')
    
    availability_dict = {}
    today = timezone.now().date()
    
    day_availability_map = {}
    for avail in availabilities:
        if avail.day_of_week not in day_availability_map:
            day_availability_map[avail.day_of_week] = []
        day_availability_map[avail.day_of_week].append({
            'start': avail.start_time.strftime('%H:%M'),
            'end': avail.end_time.strftime('%H:%M')
        })
    
    for i in range(60):
        check_date = today + timedelta(days=i)
        day_of_week_int = check_date.weekday()
        date_str = check_date.strftime('%Y-%m-%d')
        
        if day_of_week_int in day_availability_map:
            ranges = day_availability_map[day_of_week_int]
            availability_dict[date_str] = {
                'available': True,
                'ranges': ranges
            }
    
    availability_json = json.dumps(availability_dict)
    
    available_coupons = DiscountCoupon.objects.filter(
        Q(instructors=session.instructor) | Q(instructors__isnull=True),
        is_active=True,
        valid_from__lte=timezone.now(),
        valid_until__gte=timezone.now()
    ).filter(
        Q(max_uses__isnull=True) | Q(used_count__lt=F('max_uses'))
    )[:5]
    
    has_group_discount = session.subject.group_discount_per_student > 0 if session.subject else False
    
    # So the checkout page can show what is actually being bought
    instructor_profile = getattr(session.instructor, 'instructor_profile', None)
    students_enrolled = Booking.objects.filter(
        session=session, status__in=['confirmed', 'completed']
    ).aggregate(total=Sum('num_students'))['total'] or 0

    context = {
        'session': session,
        'instructor_profile': instructor_profile,
        'students_enrolled': students_enrolled,
        'num_students': num_students,
        'session_type': session_type,
        'session_types_list': session_types_list,
        'is_group_booking': num_students > 1,
        'has_group_discount': has_group_discount,
        'available_coupons': available_coupons,
        'availability_json': availability_json,
        'stripe_publishable_key': settings.STRIPE_PUBLISHABLE_KEY,
    }
    
    return render(request, "students/booking.html", context)


@student_required
@require_POST
def update_booking_price(request):
    try:
        session_id = request.POST.get('session_id')
        num_students = int(request.POST.get('num_students', 1))
        session_type = request.POST.get('session_type', 'virtual')
        duration_hours = float(request.POST.get('duration_hours', 1.0))
        coupon_code = request.POST.get('coupon_code', '').strip()
        
        session = get_object_or_404(Session, id=session_id)
        
        if not session.subject:
            return JsonResponse({
                'success': False,
                'error': 'Session pricing not configured'
            })
        
        subject = session.subject
        
        if session_type == 'virtual':
            hourly_rate = subject.online_hourly_student_fee or Decimal('0.00')
        else:
            hourly_rate = subject.in_person_hourly_student_fee or Decimal('0.00')
        
        base_price_per_student = hourly_rate * Decimal(str(duration_hours))
        base_total = base_price_per_student * num_students
        
        group_discount_percentage = Decimal('0.00')
        group_discount_amount = Decimal('0.00')
        
        if num_students > 1 and subject.group_discount_per_student > 0:
            additional_students = num_students - 1
            group_discount_percentage = min(
                additional_students * subject.group_discount_per_student,
                subject.max_group_discount
            )
            group_discount_amount = (base_total * group_discount_percentage / Decimal('100'))
        
        subtotal_after_group_discount = base_total - group_discount_amount
        
        coupon_discount = Decimal('0.00')
        if coupon_code:
            try:
                coupon = DiscountCoupon.objects.get(code=coupon_code)
                is_valid, message = coupon.is_valid(session.instructor)
                if is_valid and subtotal_after_group_discount >= coupon.min_amount:
                    coupon_discount = coupon.calculate_discount(subtotal_after_group_discount)
            except DiscountCoupon.DoesNotExist:
                pass
        
        final_amount = subtotal_after_group_discount - coupon_discount
        
        if final_amount < Decimal('0.00'):
            final_amount = Decimal('0.00')
        
        return JsonResponse({
            'success': True,
            'num_students': num_students,
            'session_type': session_type,
            'duration_hours': duration_hours,
            'base_price_per_student': float(base_price_per_student),
            'base_total': float(base_total),
            'group_discount_percentage': float(group_discount_percentage),
            'group_discount_amount': float(group_discount_amount),
            'subtotal_after_group_discount': float(subtotal_after_group_discount),
            'coupon_discount': float(coupon_discount),
            'final_amount': float(final_amount),
        })
        
    except Exception as e:
        return JsonResponse({
            'success': False,
            'error': str(e)
        })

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
            is_valid, message = coupon.is_valid(session.instructor)
            
            if not is_valid:
                return JsonResponse({'valid': False, 'message': message})
            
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
        duration_hours = float(data.get('duration_hours', 1.0))
        session_type = data.get('session_type', 'online')
        
        if not selected_date or not selected_time:
            return JsonResponse({'error': 'Date and time are required'}, status=400)
        
        if duration_hours < 1.0:
            return JsonResponse({'error': 'Minimum duration is 1 hour'}, status=400)
        
        session = get_object_or_404(Session, id=session_id)
        
        can_book, message = session.can_book()
        if not can_book:
            return JsonResponse({'error': message}, status=400)
        
        temp_booking = Booking(
            session=session,
            num_students=num_students,
            session_type=session_type,
            student=request.user,
            scheduled_date=timezone.now().date(),
            scheduled_time=timezone.now().time()
        )
        
        if coupon_code:
            try:
                coupon = DiscountCoupon.objects.get(code=coupon_code)
                temp_booking.coupon = coupon
            except DiscountCoupon.DoesNotExist:
                pass
        
        temp_booking.duration_hours = duration_hours
        final_amount = temp_booking.calculate_pricing()
        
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
                'selected_time': selected_time,
                'duration_hours': duration_hours,
                'session_type': session_type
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
        add_to_calendar = bool(data.get('add_to_calendar', False))
        first_name = data.get('first_name', '')
        last_name = data.get('last_name', '')
        email = data.get('email', '')
        phone = data.get('phone', '')
        selected_date = data.get('selected_date')
        selected_time = data.get('selected_time')
        duration_hours = float(data.get('duration_hours', 1.0))
        session_type = data.get('session_type', 'online')
        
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
        
        end_datetime = booking_datetime + timedelta(hours=duration_hours)
        
        existing_booking = Booking.objects.filter(
            session=session,
            student=request.user,
            scheduled_date=booking_datetime.date(),
            status__in=['confirmed', 'pending']
        ).filter(
            Q(scheduled_time__lt=end_datetime.time(), end_time__gt=booking_datetime.time())
        ).exists()
        
        if existing_booking:
            return JsonResponse({
                'success': False,
                'message': 'You have an overlapping booking at this time'
            }, status=400)
        
        intent = stripe.PaymentIntent.retrieve(payment_intent_id)
        
        if intent.status != 'succeeded':
            return JsonResponse({
                'success': False,
                'message': 'Payment not completed'
            }, status=400)
        
        booking = Booking(
            student=request.user,
            session=session,
            num_students=num_students,
            session_type=session_type,
            duration_hours=duration_hours,
            additional_students_info={'students': additional_students} if additional_students else {},
            student_first_name=first_name,
            student_last_name=last_name,
            student_email=email,
            student_phone=phone,
            scheduled_date=booking_datetime.date(),
            scheduled_time=booking_datetime.time(),
            end_time=end_datetime.time(),
            notes=notes,
            add_to_calendar=add_to_calendar,
            payment_status='completed',
            payment_method='card',
            stripe_payment_intent_id=payment_intent_id,
            paid_at=timezone.now(),
            status='confirmed'
        )
        
        if coupon_code:
            try:
                coupon = DiscountCoupon.objects.get(code=coupon_code)
                is_valid, msg = coupon.is_valid(session.instructor)
                
                if is_valid:
                    booking.coupon = coupon
                    coupon.used_count += 1
                    coupon.save()
            except DiscountCoupon.DoesNotExist:
                pass
        
        booking.calculate_pricing()
        
        stripe_charge_id = ''
        if hasattr(intent, 'charges') and intent.charges and hasattr(intent.charges, 'data'):
            if len(intent.charges.data) > 0:
                stripe_charge_id = intent.charges.data[0].id
        
        if not stripe_charge_id and hasattr(intent, 'latest_charge'):
            stripe_charge_id = intent.latest_charge if intent.latest_charge else ''
        
        booking.stripe_charge_id = stripe_charge_id
        booking.save()
        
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
        Booking.objects.select_related('session', 'session__instructor', 'session__subject', 'student'),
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
    
    # Add-to-calendar targets, for anyone who skipped the invite at checkout
    _booking_url = request.build_absolute_uri(
        reverse('students:booking_detail', args=[booking.booking_id])
    )
    _ics_url = request.build_absolute_uri(
        reverse('students:booking_ics', args=[booking.booking_id])
    )

    context = {
        'booking': booking,
        'review': review,
        'pricing': pricing,
        'can_review': booking.status == 'completed' and not review,
        'calendar_links': provider_links(booking, _booking_url, _ics_url),
    }

    return render(request, 'students/booking_detail.html', context)

@student_required
def announcements_list(request):
    now = timezone.now()
    current_filter = request.GET.get('filter', 'all')
    
    announcements = Announcement.objects.filter(
        target_audience__in=['all', 'students'],
        is_active=True,
        expires_at__gt=now
    ).order_by('-created_at')
    
    read_announcement_ids = list(
        AnnouncementRead.objects.filter(
            user=request.user
        ).values_list('announcement_id', flat=True)
    )
    
    if current_filter == 'unread':
        announcements = announcements.exclude(id__in=read_announcement_ids)
    elif current_filter == 'read':
        announcements = announcements.filter(id__in=read_announcement_ids)
    
    stats = {
        'total': Announcement.objects.filter(
            target_audience__in=['all', 'students'],
            is_active=True,
            expires_at__gt=now
        ).count(),
        'unread': Announcement.objects.filter(
            target_audience__in=['all', 'students'],
            is_active=True,
            expires_at__gt=now
        ).exclude(id__in=read_announcement_ids).count(),
        'read': len(read_announcement_ids)
    }
    
    paginator = Paginator(announcements, 10)
    page = request.GET.get('page')
    announcements = paginator.get_page(page)
    
    context = {
        'announcements': announcements,
        'stats': stats,
        'current_filter': current_filter,
        'read_announcement_ids': read_announcement_ids,
    }
    
    return render(request, 'students/announcements.html', context)


@student_required
def mark_announcement_read(request, announcement_id):
    if request.method == 'POST':
        announcement = get_object_or_404(Announcement, id=announcement_id)
        AnnouncementRead.objects.get_or_create(
            announcement=announcement,
            user=request.user
        )
        return JsonResponse({'success': True})
    
    return JsonResponse({'success': False})
