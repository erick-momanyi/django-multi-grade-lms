from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Sum, Count, Q, Avg
from django.utils import timezone
from datetime import timedelta, datetime
from decimal import Decimal

from .decorators import admin_required
from apps.instructors.models import (
    InstructorProfile, Session, Booking, PlatformSettings, Review, PayoutRequest, DiscountCoupon
)
from apps.main.models import FAQ
from apps.users.models import Account, SupportTicket, Favorite
from apps.students.models import StudentProfile

from django.db.models.functions import TruncMonth, TruncDay
import json

from django.http import JsonResponse


@admin_required
def dashboard(request):
    today = timezone.now().date()
    current_month_start = today.replace(day=1)
    last_month_start = (current_month_start - timedelta(days=1)).replace(day=1)
    last_month_end = current_month_start - timedelta(days=1)
    
    settings = PlatformSettings.get_settings()
    
    total_instructors = InstructorProfile.objects.filter(is_approved=True).count()
    pending_instructors = InstructorProfile.objects.filter(is_approved=False).count()
    
    total_students = Account.objects.filter(role='student', is_active=True).count()
    
    total_sessions = Session.objects.filter(status='active').count()
    
    paid_bookings = Booking.objects.filter(
        payment_status__in=['completed', 'confirmed'],
        status__in=['confirmed', 'completed']
    )
    
    completed_bookings = Booking.objects.filter(
        payment_status='completed',
        status='completed'
    )
    
    total_bookings = completed_bookings.count()
    
    current_month_bookings = completed_bookings.filter(
        scheduled_date__gte=current_month_start
    ).count()
    
    last_month_bookings = completed_bookings.filter(
        scheduled_date__gte=last_month_start,
        scheduled_date__lte=last_month_end
    ).count()
    
    if last_month_bookings > 0:
        bookings_growth = ((current_month_bookings - last_month_bookings) / last_month_bookings) * 100
    else:
        bookings_growth = 100 if current_month_bookings > 0 else 0
        
    # Total paid (for all confirmed and completed bookings)
    total_paid = paid_bookings.aggregate(
        total=Sum('final_amount')
    )['total'] or Decimal('0.00')
    
    # Total revenue (what students paid)
    total_revenue = completed_bookings.aggregate(
        total=Sum('final_amount')
    )['total'] or Decimal('0.00')
    
    last_month_paid = paid_bookings.filter(
        scheduled_date__gte=last_month_start,
        scheduled_date__lte=last_month_end
    ).aggregate(total=Sum('final_amount'))['total'] or Decimal('0.00')

    current_month_paid = paid_bookings.filter(
        scheduled_date__gte=current_month_start
    ).aggregate(total=Sum('final_amount'))['total'] or Decimal('0.00')
    if last_month_paid > 0:
        paid_growth = ((current_month_paid - last_month_paid) / last_month_paid) * 100
    else:
        paid_growth = 100 if current_month_paid > 0 else 0
        
    # Total platform fees collected (per student fee)
    total_platform_fees = completed_bookings.aggregate(
        total=Sum('platform_fee')
    )['total'] or Decimal('0.00')
    
    # Total tax collected
    total_tax = completed_bookings.aggregate(
        total=Sum('tax_amount')
    )['total'] or Decimal('0.00')
    
    # Calculate instructor earnings using the model method
    total_instructor_earnings = Decimal('0.00')
    for booking in completed_bookings:
        total_instructor_earnings += booking.get_instructor_earnings()
    
    # Platform revenue = Platform fees + Platform's share of revenue
    # Revenue after fees and tax = final_amount - platform_fee - tax
    # Instructor gets: (final_amount - platform_fee - tax) × instructor_share_percentage
    # Platform gets: platform_fee + tax + (final_amount - platform_fee - tax) × (100 - instructor_share_percentage)
    platform_revenue = total_platform_fees + total_tax + (total_revenue - total_platform_fees - total_tax - total_instructor_earnings)
    
    current_month_revenue = completed_bookings.filter(
        scheduled_date__gte=current_month_start
    ).aggregate(total=Sum('final_amount'))['total'] or Decimal('0.00')
    
    last_month_revenue = completed_bookings.filter(
        scheduled_date__gte=last_month_start,
        scheduled_date__lte=last_month_end
    ).aggregate(total=Sum('final_amount'))['total'] or Decimal('0.00')
    
    if last_month_revenue > 0:
        revenue_growth = ((current_month_revenue - last_month_revenue) / last_month_revenue) * 100
    else:
        revenue_growth = 100 if current_month_revenue > 0 else 0
    
    pending_bookings = Booking.objects.filter(
        Q(status='pending') | Q(status='confirmed'),
        payment_status='completed'
    ).count()
    
    cancelled_bookings = Booking.objects.filter(status='cancelled').count()
    
    open_support_tickets = SupportTicket.objects.filter(
        status__in=['opened', 'inprogress']
    ).count()
    
    pending_payouts = PayoutRequest.objects.filter(
        status='pending'
    ).count()
    
    recent_bookings = Booking.objects.filter(
        payment_status='completed'
    ).select_related('session', 'student', 'session__instructor').order_by('-created_at')[:10]
    
    # Top instructors by earnings
    top_instructors_data = []
    instructors = InstructorProfile.objects.filter(is_approved=True)
    
    for instructor in instructors:
        instructor_bookings = completed_bookings.filter(session__instructor=instructor.user)
        if instructor_bookings.exists():
            total_earnings = sum(booking.get_instructor_earnings() for booking in instructor_bookings)
            total_bookings_count = instructor_bookings.count()
            avatar = instructor.user.get_avatar
            name = instructor.user.get_full_name
            rating = instructor.rating
            
            top_instructors_data.append({
                'avatar': avatar,
                'name': name,
                'rating': rating,
                'total_earnings': total_earnings,
                'total_bookings': total_bookings_count
            })
    
    top_instructors_data.sort(key=lambda x: x['total_earnings'], reverse=True)
    top_instructors = top_instructors_data[:10]
    
    # Monthly revenue data for chart
    monthly_revenue_data = []
    for i in range(6, -1, -1):
        month_date = (today.replace(day=1) - timedelta(days=i*30)).replace(day=1)
        next_month = (month_date.replace(day=28) + timedelta(days=4)).replace(day=1)
        month_end = next_month - timedelta(days=1)
        
        month_bookings = completed_bookings.filter(
            scheduled_date__gte=month_date,
            scheduled_date__lte=month_end
        )
        
        month_revenue = month_bookings.aggregate(
            total=Sum('final_amount')
        )['total'] or Decimal('0.00')
        
        monthly_revenue_data.append({
            'month': month_date.strftime('%b'),
            'revenue': float(month_revenue),
            'bookings': month_bookings.count()
        })
    
    booking_status_data = [
        {'status': 'Completed', 'count': completed_bookings.count()},
        {'status': 'Pending', 'count': pending_bookings},
        {'status': 'Cancelled', 'count': cancelled_bookings}
    ]
    
    recent_reviews = Review.objects.filter(
        is_approved=True
    ).select_related('student', 'instructor').order_by('-created_at')[:5]
    
    context = {
        'total_instructors': total_instructors,
        'pending_instructors': pending_instructors,
        'total_students': total_students,
        'total_sessions': total_sessions,
        'total_bookings': total_bookings,
        'bookings_growth': bookings_growth,
        'total_revenue': total_revenue,
        'revenue_growth': revenue_growth,
        'platform_revenue': platform_revenue,
        'total_platform_fees': total_platform_fees,
        'total_tax': total_tax,
        'total_instructor_earnings': total_instructor_earnings,
        'pending_bookings': pending_bookings,
        'cancelled_bookings': cancelled_bookings,
        'open_support_tickets': open_support_tickets,
        'pending_payouts': pending_payouts,
        'recent_bookings': recent_bookings,
        'top_instructors': top_instructors,
        'monthly_revenue_data': monthly_revenue_data,
        'booking_status_data': booking_status_data,
        'recent_reviews': recent_reviews,
        'instructor_share_percentage': settings.instructor_share_percentage,
        'platform_share_percentage': 100 - settings.instructor_share_percentage,
        'platform_fee_per_student': settings.platform_fee_per_student,
        'tax_percentage': settings.tax_percentage,
        'total_paid': total_paid,
        'paid_growth': paid_growth,
    }
    
    return render(request, 'admins/dashboard.html', context)


@admin_required
def instructors(request):
    status_filter = request.GET.get('status', 'all')
    search_query = request.GET.get('search', '')
    sort_by = request.GET.get('sort', '-created_at')
    
    instructors_list = InstructorProfile.objects.select_related('user')
    
    if status_filter == 'approved':
        instructors_list = instructors_list.filter(is_approved=True)
    elif status_filter == 'pending':
        instructors_list = instructors_list.filter(is_approved=False)
    
    if search_query:
        instructors_list = instructors_list.filter(
            Q(user__first_name__icontains=search_query) |
            Q(user__last_name__icontains=search_query) |
            Q(user__email__icontains=search_query) |
            Q(subjects__icontains=search_query)
        )
    
    # Calculate earnings for each instructor and attach to the object
    instructors_with_stats = []
    for instructor in instructors_list:
        completed_bookings = Booking.objects.filter(
            session__instructor=instructor.user,
            payment_status='completed',
            status='completed'
        )
        
        # Calculate stats
        total_earnings = sum(booking.get_instructor_earnings() for booking in completed_bookings)
        total_bookings = completed_bookings.count()
        active_sessions = Session.objects.filter(instructor=instructor.user, status='active').count()
        
        # Attach stats as attributes to the instructor object
        instructor.total_earnings = total_earnings
        instructor.total_bookings = total_bookings
        instructor.active_sessions = active_sessions
        
        instructors_with_stats.append(instructor)
    
    # Apply sorting
    if sort_by == '-total_bookings':
        instructors_with_stats.sort(key=lambda x: x.total_bookings, reverse=True)
    elif sort_by == '-total_earnings':
        instructors_with_stats.sort(key=lambda x: x.total_earnings, reverse=True)
    elif sort_by == '-rating':
        instructors_with_stats.sort(key=lambda x: x.rating, reverse=True)
    elif sort_by == 'created_at':
        instructors_with_stats.sort(key=lambda x: x.created_at)
    else:  # -created_at
        instructors_with_stats.sort(key=lambda x: x.created_at, reverse=True)
    
    # Pagination
    paginator = Paginator(instructors_with_stats, 15)
    page_number = request.GET.get('page')
    instructors = paginator.get_page(page_number)
    
    # Statistics
    total_instructors = InstructorProfile.objects.count()
    approved_instructors = InstructorProfile.objects.filter(is_approved=True).count()
    pending_instructors = InstructorProfile.objects.filter(is_approved=False).count()
    
    # Calculate total platform earnings
    all_completed_bookings = Booking.objects.filter(
        payment_status='completed',
        status='completed'
    )
    total_platform_earnings = all_completed_bookings.aggregate(total=Sum('final_amount'))['total'] or Decimal('0.00')
    
    context = {
        'instructors': instructors,
        'total_instructors': total_instructors,
        'approved_instructors': approved_instructors,
        'pending_instructors': pending_instructors,
        'total_platform_earnings': total_platform_earnings,
        'status_filter': status_filter,
        'search_query': search_query,
        'sort_by': sort_by,
    }
    
    return render(request, 'admins/instructors.html', context)


@admin_required
def instructor_approve(request, instructor_id):
    """Approve an instructor"""
    if request.method == 'POST':
        instructor = get_object_or_404(InstructorProfile, id=instructor_id)
        instructor.is_approved = True
        instructor.save()
        
        messages.success(request, f'{instructor.user.get_full_name} has been approved as an instructor.')
        
        # TODO: Send email notification to instructor
        
        return redirect('admins:instructors')
    
    return redirect('admins:instructors')


@admin_required
def instructor_suspend(request, instructor_id):
    """Suspend/Unapprove an instructor"""
    if request.method == 'POST':
        instructor = get_object_or_404(InstructorProfile, id=instructor_id)
        instructor.is_approved = False
        instructor.save()
        
        messages.warning(request, f'{instructor.user.get_full_name} has been suspended.')
        
        # TODO: Send email notification to instructor
        
        return redirect('admins:instructors')
    
    return redirect('admins:instructors')


@admin_required
def instructor_delete(request, instructor_id):
    """Delete an instructor account"""
    if request.method == 'POST':
        instructor = get_object_or_404(InstructorProfile, id=instructor_id)
        user = instructor.user
        name = user.get_full_name
        
        # Check if instructor has active bookings
        active_bookings = Booking.objects.filter(
            session__instructor=user,
            status__in=['pending', 'confirmed']
        ).count()
        
        if active_bookings > 0:
            messages.error(request, f'Cannot delete {name}. They have {active_bookings} active bookings.')
            return redirect('admins:instructors')
        
        # Delete the user (cascade will delete profile)
        user.delete()
        
        messages.success(request, f'{name} has been deleted successfully.')
        
        return redirect('admins:instructors')
    
    return redirect('admins:instructors')


@admin_required
def instructor_detail(request, instructor_id):
    instructor = get_object_or_404(InstructorProfile.objects.select_related('user'), id=instructor_id)
    
    # Get completed bookings
    completed_bookings = Booking.objects.filter(
        session__instructor=instructor.user,
        payment_status='completed',
        status__in=['confirmed', 'completed']
    )
    
    # Calculate earnings
    total_earnings = sum(booking.get_instructor_earnings() for booking in completed_bookings)
    total_bookings = completed_bookings.count()
    
    active_sessions = Session.objects.filter(
        instructor=instructor.user,
        status='active'
    ).count()
    
    total_students = Booking.objects.filter(
        session__instructor=instructor.user,
        status='completed'
    ).values('student').distinct().count()
    
    # Recent bookings
    recent_bookings = Booking.objects.filter(
        session__instructor=instructor.user
    ).select_related('session', 'student').order_by('-created_at')[:10]
    
    # Recent reviews
    recent_reviews = Review.objects.filter(
        instructor=instructor.user,
        is_approved=True
    ).select_related('student').order_by('-created_at')[:10]
    
    # Sessions
    sessions = Session.objects.filter(
        instructor=instructor.user
    ).order_by('-created_at')
    
    context = {
        'instructor': instructor,
        'total_bookings': total_bookings,
        'total_earnings': total_earnings,
        'active_sessions': active_sessions,
        'total_students': total_students,
        'recent_bookings': recent_bookings,
        'recent_reviews': recent_reviews,
        'sessions': sessions,
    }
    
    return render(request, 'admins/instructor_detail.html', context)


@admin_required
def students(request):
    # Get filter parameters
    status_filter = request.GET.get('status', 'all')
    search_query = request.GET.get('search', '')
    sort_by = request.GET.get('sort', '-created_at')
    grade_filter = request.GET.get('grade', 'all')
    
    # Base queryset
    students_list = Account.objects.filter(role='student').select_related('student_profile').annotate(
        total_bookings=Count('student_bookings',
                           filter=Q(student_bookings__payment_status='completed',
                                  student_bookings__status='completed')),
        total_spent=Sum('student_bookings__final_amount',
                      filter=Q(student_bookings__payment_status='completed',
                             student_bookings__status='completed')),
        pending_bookings=Count('student_bookings',
                             filter=Q(student_bookings__status__in=['pending', 'confirmed'])),
        total_reviews=Count('given_reviews')
    )
    
    # Apply status filter
    if status_filter == 'active':
        students_list = students_list.filter(is_active=True)
    elif status_filter == 'inactive':
        students_list = students_list.filter(is_active=False)
    
    # Apply grade filter
    if grade_filter != 'all':
        students_list = students_list.filter(student_profile__grade_level=grade_filter)
    
    # Apply search filter
    if search_query:
        students_list = students_list.filter(
            Q(first_name__icontains=search_query) |
            Q(last_name__icontains=search_query) |
            Q(email__icontains=search_query) |
            Q(username__icontains=search_query)
        )
    
    # Apply sorting
    valid_sorts = ['-created_at', 'created_at', '-total_bookings', '-total_spent']
    if sort_by in valid_sorts:
        students_list = students_list.order_by(sort_by)
    else:
        students_list = students_list.order_by('-created_at')
    
    # Pagination
    paginator = Paginator(students_list, 15)
    page_number = request.GET.get('page')
    students = paginator.get_page(page_number)
    
    # Statistics
    total_students = Account.objects.filter(role='student').count()
    active_students = Account.objects.filter(role='student', is_active=True).count()
    inactive_students = Account.objects.filter(role='student', is_active=False).count()
    
    # Calculate total revenue from students
    total_student_spending = Booking.objects.filter(
        payment_status='completed',
        status='completed'
    ).aggregate(total=Sum('final_amount'))['total'] or 0
    
    # Grade level choices
    grade_choices = StudentProfile.GRADE_LEVEL_CHOICES
    
    context = {
        'students': students,
        'total_students': total_students,
        'active_students': active_students,
        'inactive_students': inactive_students,
        'total_student_spending': total_student_spending,
        'status_filter': status_filter,
        'search_query': search_query,
        'sort_by': sort_by,
        'grade_filter': grade_filter,
        'grade_choices': grade_choices,
    }
    
    return render(request, 'admins/students.html', context)


@admin_required
def student_activate(request, student_id):
    """Activate a student account"""
    if request.method == 'POST':
        student = get_object_or_404(Account, id=student_id, role='student')
        student.is_active = True
        student.save()
        
        messages.success(request, f'{student.get_full_name} has been activated.')
        
        return redirect('admins:students')
    
    return redirect('admins:students')


@admin_required
def student_deactivate(request, student_id):
    """Deactivate a student account"""
    if request.method == 'POST':
        student = get_object_or_404(Account, id=student_id, role='student')
        student.is_active = False
        student.save()
        
        messages.warning(request, f'{student.get_full_name} has been deactivated.')
        
        return redirect('admins:students')
    
    return redirect('admins:students')


@admin_required
def student_delete(request, student_id):
    """Delete a student account"""
    if request.method == 'POST':
        student = get_object_or_404(Account, id=student_id, role='student')
        name = student.get_full_name
        
        # Check if student has active bookings
        active_bookings = Booking.objects.filter(
            student=student,
            status__in=['pending', 'confirmed']
        ).count()
        
        if active_bookings > 0:
            messages.error(request, f'Cannot delete {name}. They have {active_bookings} active bookings.')
            return redirect('admins:students')
        
        # Delete the user
        student.delete()
        
        messages.success(request, f'{name} has been deleted successfully.')
        
        return redirect('admins:students')
    
    return redirect('admins:students')


@admin_required
def student_detail(request, student_id):
    """View detailed student information"""
    student = get_object_or_404(Account.objects.select_related('student_profile'), id=student_id, role='student')
    
    # Get student statistics
    total_bookings = Booking.objects.filter(
        student=student,
        payment_status='completed',
        status__in=['confirmed', 'completed']
    ).count()
    
    total_spent = Booking.objects.filter(
        student=student,
        payment_status='completed',
        status='completed'
    ).aggregate(total=Sum('final_amount'))['total'] or 0
    
    pending_bookings = Booking.objects.filter(
        student=student,
        status__in=['pending', 'confirmed']
    ).count()
    
    completed_bookings = Booking.objects.filter(
        student=student,
        payment_status='completed',
        status='completed'
    ).count()
    
    total_reviews = Review.objects.filter(student=student).count()
    
    # Recent bookings
    recent_bookings = Booking.objects.filter(
        student=student
    ).select_related('session', 'session__instructor').order_by('-created_at')[:10]
    
    # Recent reviews
    recent_reviews = Review.objects.filter(
        student=student
    ).select_related('instructor').order_by('-created_at')[:10]
    
    # Favorite instructors
    favorite_instructors = Favorite.objects.filter(
        student=student
    ).select_related('instructor', 'instructor__instructor_profile')[:5]
    
    context = {
        'student': student,
        'total_bookings': total_bookings,
        'completed_bookings': completed_bookings,
        'total_spent': total_spent,
        'pending_bookings': pending_bookings,
        'total_reviews': total_reviews,
        'recent_bookings': recent_bookings,
        'recent_reviews': recent_reviews,
        'favorite_instructors': favorite_instructors,
    }
    
    return render(request, 'admins/student_detail.html', context)


@admin_required
def bookings(request):
    # Get filter parameters
    status_filter = request.GET.get('status', 'all')
    payment_filter = request.GET.get('payment', 'all')
    search_query = request.GET.get('search', '')
    sort_by = request.GET.get('sort', '-created_at')
    date_from = request.GET.get('date_from', '')
    date_to = request.GET.get('date_to', '')
    
    # Base queryset
    bookings_list = Booking.objects.select_related(
        'student', 
        'session', 
        'session__instructor',
        'session__instructor__instructor_profile'
    ).all()
    
    # Apply status filter
    if status_filter != 'all':
        bookings_list = bookings_list.filter(status=status_filter)
    
    # Apply payment filter
    if payment_filter != 'all':
        bookings_list = bookings_list.filter(payment_status=payment_filter)
    
    # Apply date range filter
    if date_from:
        bookings_list = bookings_list.filter(scheduled_date__gte=date_from)
    if date_to:
        bookings_list = bookings_list.filter(scheduled_date__lte=date_to)
    
    # Apply search filter
    if search_query:
        bookings_list = bookings_list.filter(
            Q(booking_id__icontains=search_query) |
            Q(student__first_name__icontains=search_query) |
            Q(student__last_name__icontains=search_query) |
            Q(student__email__icontains=search_query) |
            Q(session__instructor__first_name__icontains=search_query) |
            Q(session__instructor__last_name__icontains=search_query) |
            Q(session__subject__icontains=search_query)
        )
    
    # Apply sorting
    valid_sorts = ['-created_at', 'created_at', '-scheduled_date', 'scheduled_date', '-final_amount']
    if sort_by in valid_sorts:
        bookings_list = bookings_list.order_by(sort_by)
    else:
        bookings_list = bookings_list.order_by('-created_at')
    
    # Pagination
    paginator = Paginator(bookings_list, 20)
    page_number = request.GET.get('page')
    bookings = paginator.get_page(page_number)
    
    # Statistics
    total_bookings = Booking.objects.count()
    completed_bookings = Booking.objects.filter(status='completed').count()
    pending_bookings = Booking.objects.filter(status='pending').count()
    confirmed_bookings = Booking.objects.filter(status='confirmed').count()
    cancelled_bookings = Booking.objects.filter(status='cancelled').count()
    
    # Revenue statistics
    total_revenue = Booking.objects.filter(
        payment_status='completed',
        status='completed'
    ).aggregate(total=Sum('final_amount'))['total'] or 0
    
    pending_revenue = Booking.objects.filter(
        payment_status='pending',
        status__in=['pending', 'confirmed']
    ).aggregate(total=Sum('final_amount'))['total'] or 0
    
    context = {
        'bookings': bookings,
        'total_bookings': total_bookings,
        'completed_bookings': completed_bookings,
        'pending_bookings': pending_bookings,
        'confirmed_bookings': confirmed_bookings,
        'cancelled_bookings': cancelled_bookings,
        'total_revenue': total_revenue,
        'pending_revenue': pending_revenue,
        'status_filter': status_filter,
        'payment_filter': payment_filter,
        'search_query': search_query,
        'sort_by': sort_by,
        'date_from': date_from,
        'date_to': date_to,
    }
    
    return render(request, 'admins/bookings.html', context)


@admin_required
def booking_detail(request, booking_id):
    """View detailed booking information"""
    booking = get_object_or_404(
        Booking.objects.select_related(
            'student',
            'session',
            'session__instructor',
            'session__instructor__instructor_profile',
            'student__student_profile'
        ),
        id=booking_id
    )
    
    context = {
        'booking': booking,
    }
    
    return render(request, 'admins/booking_detail.html', context)


@admin_required
def booking_cancel(request, booking_id):
    """Cancel a booking"""
    if request.method == 'POST':
        booking = get_object_or_404(Booking, id=booking_id)
        
        if booking.status in ['completed', 'cancelled']:
            messages.error(request, f'Cannot cancel a {booking.status} booking.')
            return redirect('admins:bookings')
        
        booking.status = 'cancelled'
        booking.save()
        
        messages.success(request, f'Booking {booking.booking_id} has been cancelled.')
        
        # TODO: Send email notifications to student and instructor
        # TODO: Process refund if payment was completed
        
        return redirect('admins:bookings')
    
    return redirect('admins:bookings')


@admin_required
def booking_confirm(request, booking_id):
    """Confirm a pending booking"""
    if request.method == 'POST':
        booking = get_object_or_404(Booking, id=booking_id)
        
        if booking.status != 'pending':
            messages.error(request, 'Only pending bookings can be confirmed.')
            return redirect('admins:bookings')
        
        booking.status = 'confirmed'
        booking.save()
        
        messages.success(request, f'Booking {booking.booking_id} has been confirmed.')
        
        # TODO: Send email notification to student and instructor
        
        return redirect('admins:bookings')
    
    return redirect('admins:bookings')


@admin_required
def booking_complete(request, booking_id):
    """Mark a booking as completed"""
    if request.method == 'POST':
        booking = get_object_or_404(Booking, id=booking_id)
        
        if booking.status != 'confirmed':
            messages.error(request, 'Only confirmed bookings can be marked as completed.')
            return redirect('admins:bookings')
        
        booking.status = 'completed'
        if booking.payment_status == 'pending':
            booking.payment_status = 'completed'
        booking.save()
        
        messages.success(request, f'Booking {booking.booking_id} has been marked as completed.')
        
        return redirect('admins:bookings')
    
    return redirect('admins:bookings')


@admin_required
def sessions(request):
    # Get filter parameters
    status_filter = request.GET.get('status', 'all')
    search_query = request.GET.get('search', '')
    sort_by = request.GET.get('sort', '-created_at')
    
    # Base queryset
    sessions_list = Session.objects.select_related(
        'instructor',
        'instructor__instructor_profile'
    ).all()
    
    # Apply status filter
    if status_filter == 'active':
        sessions_list = sessions_list.filter(status='active')
    elif status_filter == 'pending':
        sessions_list = sessions_list.filter(status='pending')
    elif status_filter == 'draft':
        sessions_list = sessions_list.filter(status='draft')
    elif status_filter == 'inactive':
        sessions_list = sessions_list.filter(status='inactive')
    
    # Apply search filter
    if search_query:
        sessions_list = sessions_list.filter(
            Q(subject__icontains=search_query) |
            Q(description__icontains=search_query) |
            Q(instructor__first_name__icontains=search_query) |
            Q(instructor__last_name__icontains=search_query)
        )
    
    # Apply sorting
    valid_sorts = ['-created_at', 'created_at', '-base_price', 'base_price', 'subject']
    if sort_by in valid_sorts:
        sessions_list = sessions_list.order_by(sort_by)
    else:
        sessions_list = sessions_list.order_by('-created_at')
    
    # Calculate statistics
    stats = {
        'total': Session.objects.count(),
        'active': Session.objects.filter(status='active').count(),
        'pending': Session.objects.filter(status='pending').count(),
        'draft': Session.objects.filter(status='draft').count(),
        'inactive': Session.objects.filter(status='inactive').count(),
    }
    
    # Pagination
    paginator = Paginator(sessions_list, 9)
    page_number = request.GET.get('page')
    sessions = paginator.get_page(page_number)
    
    context = {
        'sessions': sessions,
        'stats': stats,
        'current_status': status_filter,
        'search_query': search_query,
        'sort_by': sort_by,
    }
    
    return render(request, 'admins/sessions.html', context)


@admin_required
def session_approve(request, session_id):
    """Approve a pending session"""
    session = get_object_or_404(Session, id=session_id)
    
    if session.status != 'pending':
        messages.error(request, 'Only pending sessions can be approved.')
        return redirect('admins:sessions')
    
    session.status = 'active'
    session.save()
    
    messages.success(request, f'Session "{session.subject}" has been approved.')
    
    # TODO: Send email notification to instructor
    
    return redirect('admins:sessions')


@admin_required
def session_reject(request, session_id):
    """Reject a pending session"""
    session = get_object_or_404(Session, id=session_id)
        
    if session.status != 'pending':
        messages.error(request, 'Only pending sessions can be rejected.')
        return redirect('admins:sessions')
    
    session.status = 'inactive'
    session.save()
    
    messages.success(request, f'Session "{session.subject}" has been rejected.')
    
    # TODO: Send email notification to instructor
    
    return redirect('admins:sessions')

@admin_required
def session_deactivate(request, session_id):
    """Deactivate an active session"""
    session = get_object_or_404(Session, id=session_id)
    
    if session.status != 'active':
        messages.error(request, 'Only active sessions can be deactivated.')
        return redirect('admins:sessions')
    
    session.status = 'inactive'
    session.save()
    
    messages.success(request, f'Session "{session.subject}" has been deactivated.')
    return redirect('admins:sessions')

@admin_required
def session_activate(request, session_id):
    """Activate an inactive session"""
    session = get_object_or_404(Session, id=session_id)
    
    if session.status != 'inactive':
        messages.error(request, 'Only inactive sessions can be activated.')
        return redirect('admins:sessions')
    
    session.status = 'active'
    session.save()
    
    messages.success(request, f'Session "{session.subject}" has been activated.')
    return redirect('admins:sessions')


@admin_required
def session_delete(request, session_id):
    """Delete a session"""
    if request.method == 'POST':
        session = get_object_or_404(Session, id=session_id)
        
        # Check if session has any bookings
        if session.bookings.exists():
            messages.error(request, 'Cannot delete a session with existing bookings.')
            return redirect('admins:sessions')
        
        subject = session.subject
        session.delete()
        
        messages.success(request, f'Session "{subject}" has been deleted.')
        
        return redirect('admins:sessions')
    
    return redirect('admins:sessions')

@admin_required
def revenue(request):
    period = request.GET.get('period', 'month')
    year = int(request.GET.get('year', timezone.now().year))
    month = int(request.GET.get('month', timezone.now().month))
    
    settings = PlatformSettings.get_settings()
    
    completed_bookings = Booking.objects.filter(
        status='completed',
        payment_status='completed'
    )
    
    # Total revenue (what students paid)
    total_revenue = completed_bookings.aggregate(
        total=Sum('final_amount')
    )['total'] or Decimal('0.00')
    
    # Platform fees collected (per student fee)
    platform_fees = completed_bookings.aggregate(
        total=Sum('platform_fee')
    )['total'] or Decimal('0.00')
    
    # Tax collected
    total_tax = completed_bookings.aggregate(
        total=Sum('tax_amount')
    )['total'] or Decimal('0.00')
    
    # Calculate instructor earnings
    instructor_earnings = sum(booking.get_instructor_earnings() for booking in completed_bookings)
    
    # Platform earnings = Platform fees + Tax + Platform's share of revenue
    # Revenue after platform fee and tax
    revenue_after_fees_tax = total_revenue - platform_fees - total_tax
    
    # Platform's share of revenue (the remaining after instructor gets their share)
    platform_share_of_revenue = revenue_after_fees_tax - instructor_earnings
    
    # Total platform earnings
    platform_earnings = platform_fees + total_tax + platform_share_of_revenue
    
    total_bookings = completed_bookings.count()
    avg_booking_value = completed_bookings.aggregate(
        avg=Avg('final_amount')
    )['avg'] or Decimal('0.00')
    
    if period == 'year':
        revenue_data = completed_bookings.filter(
            created_at__year=year
        ).annotate(
            period=TruncMonth('created_at')
        ).values('period').annotate(
            revenue=Sum('final_amount'),
            bookings=Count('id')
        ).order_by('period')
    elif period == 'month':
        revenue_data = completed_bookings.filter(
            created_at__year=year,
            created_at__month=month
        ).annotate(
            period=TruncDay('created_at')
        ).values('period').annotate(
            revenue=Sum('final_amount'),
            bookings=Count('id')
        ).order_by('period')
    else:
        start_date = timezone.now() - timedelta(days=30)
        revenue_data = completed_bookings.filter(
            created_at__gte=start_date
        ).annotate(
            period=TruncDay('created_at')
        ).values('period').annotate(
            revenue=Sum('final_amount'),
            bookings=Count('id')
        ).order_by('period')
    
    # Top instructors by earnings
    top_instructors_data = []
    instructors = Account.objects.filter(role='instructor')
    
    for instructor in instructors:
        instructor_bookings = completed_bookings.filter(session__instructor=instructor)
        if instructor_bookings.exists():
            total_earnings = sum(booking.get_instructor_earnings() for booking in instructor_bookings)
            total_bookings_count = instructor_bookings.count()
            
            top_instructors_data.append({
                'instructor': instructor,
                'total_revenue': total_earnings,
                'total_bookings': total_bookings_count
            })
    
    top_instructors_data.sort(key=lambda x: x['total_revenue'], reverse=True)
    top_instructors = top_instructors_data[:10]
    
    # Top sessions
    top_sessions = Session.objects.filter(
        bookings__status='completed',
        bookings__payment_status='completed'
    ).annotate(
        total_revenue=Sum('bookings__final_amount'),
        total_bookings=Count('bookings', distinct=True)
    ).select_related('instructor').order_by('-total_revenue')[:10]
    
    recent_transactions = completed_bookings.select_related(
        'student',
        'session',
        'session__instructor'
    ).order_by('-created_at')[:20]
    
    revenue_list = []
    for item in revenue_data:
        revenue_list.append({
            'period': item['period'].isoformat() if item['period'] else '',
            'revenue': float(item['revenue'] or 0),
            'bookings': item['bookings']
        })
    
    context = {
        'total_revenue': total_revenue,
        'platform_earnings': platform_earnings,
        'platform_fees': platform_fees,
        'total_tax': total_tax,
        'platform_share_of_revenue': platform_share_of_revenue,
        'instructor_earnings': instructor_earnings,
        'total_bookings': total_bookings,
        'avg_booking_value': avg_booking_value,
        'revenue_data': revenue_list,
        'top_instructors': top_instructors,
        'top_sessions': top_sessions,
        'recent_transactions': recent_transactions,
        'period': period,
        'year': year,
        'month': month,
        'settings': settings,
    }
    
    return render(request, 'admins/revenue.html', context)


@admin_required
def payouts(request):
    status_filter = request.GET.get('status', 'all')
    search_query = request.GET.get('search', '')
    sort_by = request.GET.get('sort', '-created_at')
    
    payouts_list = PayoutRequest.objects.select_related(
        'instructor',
        'instructor__instructor_profile',
        'processed_by'
    ).all()
    
    if status_filter != 'all':
        payouts_list = payouts_list.filter(status=status_filter)
    
    if search_query:
        payouts_list = payouts_list.filter(
            Q(instructor__first_name__icontains=search_query) |
            Q(instructor__last_name__icontains=search_query) |
            Q(instructor__email__icontains=search_query)
        )
    
    valid_sorts = ['-created_at', 'created_at', '-amount', 'amount']
    if sort_by in valid_sorts:
        payouts_list = payouts_list.order_by(sort_by)
    else:
        payouts_list = payouts_list.order_by('-created_at')
    
    stats = {
        'total': PayoutRequest.objects.count(),
        'pending': PayoutRequest.objects.filter(status='pending').count(),
        'processing': PayoutRequest.objects.filter(status='processing').count(),
        'completed': PayoutRequest.objects.filter(status='completed').count(),
        'rejected': PayoutRequest.objects.filter(status='rejected').count(),
        'total_amount': PayoutRequest.objects.filter(status='completed').aggregate(
            total=Sum('amount')
        )['total'] or 0,
    }
    
    paginator = Paginator(payouts_list, 20)
    page_number = request.GET.get('page')
    payouts = paginator.get_page(page_number)
    
    context = {
        'payouts': payouts,
        'stats': stats,
        'current_status': status_filter,
        'search_query': search_query,
        'sort_by': sort_by,
    }
    
    return render(request, 'admins/payouts.html', context)


@admin_required
def payout_approve(request, payout_id):
    if request.method == 'POST':
        payout = get_object_or_404(PayoutRequest, id=payout_id)
        
        if payout.status != 'pending':
            messages.error(request, 'Only pending payouts can be approved.')
            return redirect('admins:payouts')
        
        payout.status = 'completed'
        payout.processed_at = timezone.now()
        payout.processed_by = request.user
        payout.save()
        
        messages.success(request, f'Payout of ${payout.amount} to {payout.instructor.get_full_name} has been approved.')
        
        return redirect('admins:payouts')
    
    return redirect('admins:payouts')


@admin_required
def payout_reject(request, payout_id):
    if request.method == 'POST':
        payout = get_object_or_404(PayoutRequest, id=payout_id)
        
        if payout.status != 'pending':
            messages.error(request, 'Only pending payouts can be rejected.')
            return redirect('admins:payouts')
        
        reason = request.POST.get('reason', '')
        
        payout.status = 'rejected'
        payout.processed_at = timezone.now()
        payout.processed_by = request.user
        payout.notes = reason
        payout.save()
        
        messages.success(request, f'Payout request from {payout.instructor.get_full_name} has been rejected.')
        
        return redirect('admins:payouts')
    
    return redirect('admins:payouts')


@admin_required
def coupons(request):
    status_filter = request.GET.get('status', 'all')
    search_query = request.GET.get('search', '')
    sort_by = request.GET.get('sort', '-created_at')
    
    coupons_list = DiscountCoupon.objects.select_related('created_by').prefetch_related('instructors').all()
    
    if status_filter == 'active':
        coupons_list = coupons_list.filter(is_active=True, valid_until__gte=timezone.now())
    elif status_filter == 'inactive':
        coupons_list = coupons_list.filter(is_active=False)
    elif status_filter == 'expired':
        coupons_list = coupons_list.filter(valid_until__lt=timezone.now())
    
    if search_query:
        coupons_list = coupons_list.filter(
            Q(code__icontains=search_query)
        )
    
    valid_sorts = ['-created_at', 'created_at', '-discount_value', 'discount_value', 'code']
    if sort_by in valid_sorts:
        coupons_list = coupons_list.order_by(sort_by)
    else:
        coupons_list = coupons_list.order_by('-created_at')
    
    now = timezone.now()
    stats = {
        'total': DiscountCoupon.objects.count(),
        'active': DiscountCoupon.objects.filter(is_active=True, valid_until__gte=now).count(),
        'inactive': DiscountCoupon.objects.filter(is_active=False).count(),
        'expired': DiscountCoupon.objects.filter(valid_until__lt=now).count(),
    }
    
    paginator = Paginator(coupons_list, 20)
    page_number = request.GET.get('page')
    coupons = paginator.get_page(page_number)
    
    context = {
        'coupons': coupons,
        'stats': stats,
        'current_status': status_filter,
        'search_query': search_query,
        'sort_by': sort_by,
    }
    
    return render(request, 'admins/coupons.html', context)


@admin_required
def coupon_create(request):
    if request.method == 'POST':
        code = request.POST.get('code', '').upper().strip()
        discount_type = request.POST.get('discount_type')
        discount_value = request.POST.get('discount_value')
        valid_from = request.POST.get('valid_from')
        valid_until = request.POST.get('valid_until')
        max_uses = request.POST.get('max_uses')
        min_amount = request.POST.get('min_amount', 0)
        is_active = request.POST.get('is_active') == 'on'
        
        if DiscountCoupon.objects.filter(code=code).exists():
            messages.error(request, f'Coupon code "{code}" already exists.')
            return redirect('admins:coupons')
        
        coupon = DiscountCoupon.objects.create(
            code=code,
            discount_type=discount_type,
            discount_value=discount_value,
            valid_from=valid_from,
            valid_until=valid_until,
            max_uses=max_uses if max_uses else None,
            min_amount=min_amount,
            is_active=is_active,
            created_by=request.user
        )
        
        messages.success(request, f'Coupon "{code}" created successfully.')
        return redirect('admins:coupons')
    
    return redirect('admins:coupons')


@admin_required
def coupon_toggle(request, coupon_id):
    if request.method == 'POST':
        coupon = get_object_or_404(DiscountCoupon, id=coupon_id)
        coupon.is_active = not coupon.is_active
        coupon.save()
        
        status = "activated" if coupon.is_active else "deactivated"
        messages.success(request, f'Coupon "{coupon.code}" has been {status}.')
        
        return redirect('admins:coupons')
    
    return redirect('admins:coupons')


@admin_required
def coupon_update(request, coupon_id):
    coupon = get_object_or_404(DiscountCoupon, id=coupon_id)
    
    if request.method == 'POST':
        code = request.POST.get('code', '').upper().strip()
        discount_type = request.POST.get('discount_type')
        discount_value = request.POST.get('discount_value')
        valid_from = request.POST.get('valid_from')
        valid_until = request.POST.get('valid_until')
        max_uses = request.POST.get('max_uses')
        min_amount = request.POST.get('min_amount', 0)
        is_active = request.POST.get('is_active') == 'on'
        
        if code != coupon.code and DiscountCoupon.objects.filter(code=code).exists():
            messages.error(request, f'Coupon code "{code}" already exists.')
            return redirect('admins:coupons')
        
        coupon.code = code
        coupon.discount_type = discount_type
        coupon.discount_value = discount_value
        coupon.valid_from = valid_from
        coupon.valid_until = valid_until
        coupon.max_uses = max_uses if max_uses else None
        coupon.min_amount = min_amount
        coupon.is_active = is_active
        coupon.save()
        
        messages.success(request, f'Coupon "{code}" updated successfully.')
        return redirect('admins:coupons')
    
    return redirect('admins:coupons')


@admin_required
def coupon_delete(request, coupon_id):
    if request.method == 'POST':
        coupon = get_object_or_404(DiscountCoupon, id=coupon_id)
        code = coupon.code
        coupon.delete()
        
        messages.success(request, f'Coupon "{code}" has been deleted.')
        
        return redirect('admins:coupons')
    
    return redirect('admins:coupons')


@admin_required
def reviews(request):
    status_filter = request.GET.get('status', 'all')
    rating_filter = request.GET.get('rating', 'all')
    search_query = request.GET.get('search', '')
    sort_by = request.GET.get('sort', '-created_at')
    
    reviews_list = Review.objects.select_related(
        'student',
        'instructor',
        'instructor__instructor_profile',
        'booking',
        'booking__session'
    ).all()
    
    if status_filter == 'approved':
        reviews_list = reviews_list.filter(is_approved=True, is_flagged=False)
    elif status_filter == 'flagged':
        reviews_list = reviews_list.filter(is_flagged=True)
    elif status_filter == 'pending':
        reviews_list = reviews_list.filter(is_approved=False, is_flagged=False)
    
    if rating_filter != 'all':
        reviews_list = reviews_list.filter(rating=int(rating_filter))
    
    if search_query:
        reviews_list = reviews_list.filter(
            Q(student__first_name__icontains=search_query) |
            Q(student__last_name__icontains=search_query) |
            Q(instructor__first_name__icontains=search_query) |
            Q(instructor__last_name__icontains=search_query) |
            Q(comment__icontains=search_query)
        )
    
    valid_sorts = ['-created_at', 'created_at', '-rating', 'rating']
    if sort_by in valid_sorts:
        reviews_list = reviews_list.order_by(sort_by)
    else:
        reviews_list = reviews_list.order_by('-created_at')
    
    stats = {
        'total': Review.objects.count(),
        'approved': Review.objects.filter(is_approved=True, is_flagged=False).count(),
        'pending': Review.objects.filter(is_approved=False, is_flagged=False).count(),
        'flagged': Review.objects.filter(is_flagged=True).count(),
        'average_rating': Review.objects.filter(is_approved=True).aggregate(
            avg=Avg('rating')
        )['avg'] or 0,
    }
    
    paginator = Paginator(reviews_list, 20)
    page_number = request.GET.get('page')
    reviews = paginator.get_page(page_number)
    
    context = {
        'reviews': reviews,
        'stats': stats,
        'current_status': status_filter,
        'current_rating': rating_filter,
        'search_query': search_query,
        'sort_by': sort_by,
    }
    
    return render(request, 'admins/reviews.html', context)


@admin_required
def review_approve(request, review_id):
    if request.method == 'POST':
        review = get_object_or_404(Review, id=review_id)
        
        review.is_approved = True
        review.is_flagged = False
        review.save()
        
        # Update instructor rating
        review.instructor.instructor_profile.update_rating()
        
        messages.success(request, f'Review from {review.student.get_full_name} has been approved.')
        
        return redirect('admins:reviews')
    
    return redirect('admins:reviews')


@admin_required
def review_flag(request, review_id):
    if request.method == 'POST':
        review = get_object_or_404(Review, id=review_id)
        
        review.is_flagged = True
        review.is_approved = False
        review.save()
        
        # Update instructor rating
        review.instructor.instructor_profile.update_rating()
        
        messages.success(request, f'Review from {review.student.get_full_name} has been flagged.')
        
        return redirect('admins:reviews')
    
    return redirect('admins:reviews')


@admin_required
def review_delete(request, review_id):
    if request.method == 'POST':
        review = get_object_or_404(Review, id=review_id)
        student_name = review.student.get_full_name
        instructor = review.instructor
        
        review.delete()
        
        # Update instructor rating after deletion
        instructor.instructor_profile.update_rating()
        
        messages.success(request, f'Review from {student_name} has been deleted.')
        
        return redirect('admins:reviews')
    
    return redirect('admins:reviews')

@admin_required
def reports(request):
    end_date = timezone.now().date()
    start_date = end_date - timedelta(days=30)
    
    date_range = request.GET.get('range', '30')
    if date_range == '7':
        start_date = end_date - timedelta(days=7)
    elif date_range == '30':
        start_date = end_date - timedelta(days=30)
    elif date_range == '90':
        start_date = end_date - timedelta(days=90)
    elif date_range == '365':
        start_date = end_date - timedelta(days=365)
    elif date_range == 'custom':
        start_date_str = request.GET.get('start_date')
        end_date_str = request.GET.get('end_date')
        if start_date_str and end_date_str:
            try:
                start_date = datetime.strptime(start_date_str, '%Y-%m-%d').date()
                end_date = datetime.strptime(end_date_str, '%Y-%m-%d').date()
            except ValueError:
                pass
    
    settings = PlatformSettings.get_settings()
    
    # Revenue Statistics
    completed_bookings = Booking.objects.filter(
        payment_status='completed',
        status='completed',
        scheduled_date__range=[start_date, end_date]
    )
    
    revenue_data = completed_bookings.aggregate(
        total_revenue=Sum('final_amount'),
        total_bookings=Count('id'),
        avg_booking_value=Avg('final_amount'),
        total_students=Sum('num_students'),
        total_platform_fees=Sum('platform_fee'),
        total_tax=Sum('tax_amount')
    )
    
    total_revenue = revenue_data['total_revenue'] or Decimal('0.00')
    platform_fees = revenue_data['total_platform_fees'] or Decimal('0.00')
    total_tax = revenue_data['total_tax'] or Decimal('0.00')
    
    # Calculate instructor earnings
    instructor_earnings = sum(booking.get_instructor_earnings() for booking in completed_bookings)
    
    # Platform earnings calculation
    revenue_after_fees_tax = total_revenue - platform_fees - total_tax
    platform_share_of_revenue = revenue_after_fees_tax - instructor_earnings
    platform_earnings = platform_fees + total_tax + platform_share_of_revenue
    
    # User Statistics
    user_stats = {
        'total_users': Account.objects.filter(created_at__date__range=[start_date, end_date]).count(),
        'new_students': Account.objects.filter(role='student', created_at__date__range=[start_date, end_date]).count(),
        'new_instructors': Account.objects.filter(role='instructor', created_at__date__range=[start_date, end_date]).count(),
    }
    
    # Active users
    active_student_ids = Booking.objects.filter(
        scheduled_date__range=[start_date, end_date]
    ).values_list('student_id', flat=True).distinct()
    
    active_instructor_ids = Booking.objects.filter(
        scheduled_date__range=[start_date, end_date]
    ).values_list('session__instructor_id', flat=True).distinct()
    
    active_user_ids = set(list(active_student_ids) + list(active_instructor_ids))
    user_stats['active_users'] = len(active_user_ids)
    
    # Booking Statistics
    booking_stats = {
        'total_bookings': revenue_data['total_bookings'] or 0,
        'completed': completed_bookings.count(),
        'cancelled': Booking.objects.filter(status='cancelled', scheduled_date__range=[start_date, end_date]).count(),
        'pending': Booking.objects.filter(status='pending', scheduled_date__range=[start_date, end_date]).count(),
    }
    
    # Session Statistics
    session_stats = {
        'total_sessions': Session.objects.filter(created_at__date__range=[start_date, end_date]).count(),
        'active_sessions': Session.objects.filter(status='active').count(),
        'total_hours': completed_bookings.aggregate(
            total=Sum('session__duration')
        )['total'] or 0,
    }
    session_stats['total_hours'] = session_stats['total_hours'] / 60
    
    # Daily Revenue Chart Data
    daily_revenue_qs = completed_bookings.values('scheduled_date').annotate(
        revenue=Sum('final_amount'),
        bookings=Count('id')
    ).order_by('scheduled_date')
    
    revenue_chart_labels = []
    revenue_chart_data = []
    
    for item in daily_revenue_qs:
        date_obj = item['scheduled_date']
        if isinstance(date_obj, datetime):
            date_obj = date_obj.date()
        revenue_chart_labels.append(date_obj.strftime('%Y-%m-%d'))
        revenue_chart_data.append(float(item['revenue']))
    
    # Top Instructors
    top_instructors_data = []
    instructors = InstructorProfile.objects.all()
    
    for instructor in instructors:
        instructor_bookings = completed_bookings.filter(session__instructor=instructor.user)
        if instructor_bookings.exists():
            total_earnings = sum(booking.get_instructor_earnings() for booking in instructor_bookings)
            total_bookings_count = instructor_bookings.count()
            
            top_instructors_data.append({
                'profile': instructor,
                'total_earnings': total_earnings,
                'total_bookings': total_bookings_count
            })
    
    top_instructors_data.sort(key=lambda x: x['total_earnings'], reverse=True)
    top_instructors = top_instructors_data[:10]
    
    # Top Students
    top_students = Account.objects.filter(role='student').annotate(
        total_spent=Sum(
            'student_bookings__final_amount',
            filter=Q(
                student_bookings__payment_status='completed',
                student_bookings__status='completed',
                student_bookings__scheduled_date__range=[start_date, end_date]
            )
        ),
        total_bookings=Count(
            'student_bookings',
            filter=Q(
                student_bookings__status='completed',
                student_bookings__scheduled_date__range=[start_date, end_date]
            )
        )
    ).filter(total_bookings__gt=0).order_by('-total_spent')[:10]
    
    # Popular Sessions
    popular_sessions = Session.objects.annotate(
        bookings_count=Count(
            'bookings',
            filter=Q(
                bookings__status='completed',
                bookings__scheduled_date__range=[start_date, end_date]
            )
        ),
        total_revenue=Sum(
            'bookings__final_amount',
            filter=Q(
                bookings__payment_status='completed',
                bookings__status='completed',
                bookings__scheduled_date__range=[start_date, end_date]
            )
        )
    ).filter(bookings_count__gt=0).order_by('-bookings_count')[:10]
    
    # Review Statistics
    review_stats = {
        'total_reviews': Review.objects.filter(created_at__date__range=[start_date, end_date]).count(),
        'average_rating': Review.objects.filter(
            is_approved=True,
            created_at__date__range=[start_date, end_date]
        ).aggregate(avg=Avg('rating'))['avg'] or 0,
        'five_star': Review.objects.filter(rating=5, created_at__date__range=[start_date, end_date]).count(),
        'four_star': Review.objects.filter(rating=4, created_at__date__range=[start_date, end_date]).count(),
        'three_star': Review.objects.filter(rating=3, created_at__date__range=[start_date, end_date]).count(),
        'two_star': Review.objects.filter(rating=2, created_at__date__range=[start_date, end_date]).count(),
        'one_star': Review.objects.filter(rating=1, created_at__date__range=[start_date, end_date]).count(),
    }
    
    context = {
        'start_date': start_date,
        'end_date': end_date,
        'date_range': date_range,
        'total_revenue': total_revenue,
        'platform_earnings': platform_earnings,
        'platform_fees': platform_fees,
        'total_tax': total_tax,
        'platform_share_of_revenue': platform_share_of_revenue,
        'instructor_earnings': instructor_earnings,
        'avg_booking_value': revenue_data['avg_booking_value'] or Decimal('0.00'),
        'user_stats': user_stats,
        'booking_stats': booking_stats,
        'session_stats': session_stats,
        'review_stats': review_stats,
        'top_instructors': top_instructors,
        'top_students': top_students,
        'popular_sessions': popular_sessions,
        'revenue_chart_labels': json.dumps(revenue_chart_labels),
        'revenue_chart_data': json.dumps(revenue_chart_data),
        'settings': settings,
    }
    
    return render(request, 'admins/reports.html', context)


@admin_required
def settings(request):
    if request.method == 'POST':
        user = request.user
        
        # Update basic info
        user.first_name = request.POST.get('first_name')
        user.last_name = request.POST.get('last_name')
        user.email = request.POST.get('email')
        user.phone = request.POST.get('phone')
        
        gender = request.POST.get('gender')
        if gender:
            user.gender = int(gender)
        
        date_of_birth = request.POST.get('date_of_birth')
        if date_of_birth:
            user.date_of_birth = date_of_birth
        
        user.location = request.POST.get('location')
        user.bio = request.POST.get('bio')
        
        # Handle profile photo
        if 'profile_photo' in request.FILES:
            user.profile_picture = request.FILES['profile_photo']
        
        user.save()
        messages.success(request, 'Profile updated successfully!')
        return redirect('admins:settings')
    
    context = {
        'active_tab': 'profile'
    }
    return render(request, 'admins/settings.html', context)


@admin_required
def settings_security(request):
    if request.method == 'POST':
        current_password = request.POST.get('current_password')
        new_password = request.POST.get('new_password')
        confirm_password = request.POST.get('confirm_password')
        
        if not request.user.check_password(current_password):
            messages.error(request, 'Current password is incorrect.')
            return redirect('admins:settings_security')
        
        if new_password != confirm_password:
            messages.error(request, 'New passwords do not match.')
            return redirect('admins:settings_security')
        
        if len(new_password) < 8:
            messages.error(request, 'Password must be at least 8 characters long.')
            return redirect('admins:settings_security')
        
        request.user.set_password(new_password)
        request.user.save()
        
        # Re-authenticate the user
        from django.contrib.auth import update_session_auth_hash
        update_session_auth_hash(request, request.user)
        
        messages.success(request, 'Password changed successfully!')
        return redirect('admins:settings_security')
    
    context = {
        'active_tab': 'security'
    }
    return render(request, 'admins/settings.html', context)


@admin_required
def settings_notifications(request):
    if request.method == 'POST':
        user = request.user
        
        # Email notifications
        user.email_booking_notifications = 'email_booking_notifications' in request.POST
        user.email_payment_updates = 'email_payment_updates' in request.POST
        user.email_new_messages = 'email_new_messages' in request.POST
        user.email_promotions = 'email_promotions' in request.POST
        
        # SMS notifications
        user.sms_booking_reminders = 'sms_booking_reminders' in request.POST
        user.sms_urgent_updates = 'sms_urgent_updates' in request.POST
        
        user.save()
        messages.success(request, 'Notification preferences updated successfully!')
        return redirect('admins:settings_notifications')
    
    context = {
        'active_tab': 'notifications'
    }
    return render(request, 'admins/settings.html', context)

@admin_required
def settings_platform(request):
    platform_settings = PlatformSettings.get_settings()
    
    if request.method == 'POST':
        platform_settings.platform_fee_per_student = Decimal(request.POST.get('platform_fee_per_student'))
        platform_settings.instructor_share_percentage = Decimal(request.POST.get('instructor_share_percentage'))
        platform_settings.minimum_payout_amount = Decimal(request.POST.get('minimum_payout_amount'))
        platform_settings.tax_percentage = Decimal(request.POST.get('tax_percentage'))
        platform_settings.updated_by = request.user
        platform_settings.save()
        
        messages.success(request, 'Platform settings updated successfully!')
        return redirect('admins:settings_platform')
    
    context = {
        'active_tab': 'platform',
        'platform_settings': platform_settings
    }
    return render(request, 'admins/settings.html', context)

@admin_required
def settings_faqs(request):
    if request.user.role != 'admin':
        messages.error(request, 'Access denied.')
        return redirect('main:home')
    
    faqs = FAQ.objects.all()
    
    context = {
        'user': request.user,
        'active_tab': 'faqs',
        'faqs': faqs,
    }
    return render(request, 'admins/settings.html', context)

@admin_required
def add_faq(request):
    if request.user.role != 'admin':
        return JsonResponse({'success': False, 'error': 'Access denied'}, status=403)
    
    try:
        question = request.POST.get('question', '').strip()
        answer = request.POST.get('answer', '').strip()
        order = int(request.POST.get('order', 0))
        is_active = request.POST.get('is_active') == 'on'
        
        if not question or not answer:
            messages.error(request, 'Question and answer are required.')
            return redirect('admins:settings_faqs')
        
        FAQ.objects.create(
            question=question,
            answer=answer,
            order=order,
            is_active=is_active
        )
        
        messages.success(request, 'FAQ added successfully!')
        return redirect('admins:settings_faqs')
    
    except Exception as e:
        messages.error(request, f'Error adding FAQ: {str(e)}')
        return redirect('admins:settings_faqs')

@admin_required
def edit_faq(request, faq_id):
    if request.user.role != 'admin':
        return JsonResponse({'success': False, 'error': 'Access denied'}, status=403)
    
    try:
        faq = get_object_or_404(FAQ, id=faq_id)
        
        question = request.POST.get('question', '').strip()
        answer = request.POST.get('answer', '').strip()
        order = int(request.POST.get('order', 0))
        is_active = request.POST.get('is_active') == 'on'
        
        if not question or not answer:
            messages.error(request, 'Question and answer are required.')
            return redirect('admins:settings_faqs')
        
        faq.question = question
        faq.answer = answer
        faq.order = order
        faq.is_active = is_active
        faq.save()
        
        messages.success(request, 'FAQ updated successfully!')
        return redirect('admins:settings_faqs')
    
    except Exception as e:
        messages.error(request, f'Error updating FAQ: {str(e)}')
        return redirect('admins:settings_faqs')

@admin_required
def toggle_faq_status(request, faq_id):
    if request.user.role != 'admin':
        return JsonResponse({'success': False, 'error': 'Access denied'}, status=403)
    
    try:
        import json
        data = json.loads(request.body)
        faq = get_object_or_404(FAQ, id=faq_id)
        faq.is_active = data.get('is_active', False)
        faq.save()
        
        return JsonResponse({'success': True})
    
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=400)

@admin_required
def delete_faq(request, faq_id):
    if request.user.role != 'admin':
        return JsonResponse({'success': False, 'error': 'Access denied'}, status=403)
    
    try:
        faq = get_object_or_404(FAQ, id=faq_id)
        faq.delete()
        
        return JsonResponse({'success': True})
    
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=400)

@admin_required
def delete_profile_photo(request):
    if request.method == 'POST':
        try:
            user = request.user
            if user.profile_picture:
                user.profile_picture.delete()
                user.profile_picture = None
                user.save()
            return JsonResponse({'success': True})
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)})
    return JsonResponse({'success': False, 'error': 'Invalid request method'})


@admin_required
def toggle_two_factor(request):
    if request.method == 'POST':
        try:
            import json
            data = json.loads(request.body)
            enabled = data.get('enabled', False)
            
            user = request.user
            user.two_factor_enabled = enabled
            user.save()
            
            return JsonResponse({'success': True})
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)})
    return JsonResponse({'success': False, 'error': 'Invalid request method'})


@admin_required
def activity_logs(request):
    context = {}
    return render(request, 'admins/activity_logs.html', context)

@admin_required
def support_tickets(request):
    status_filter = request.GET.get('status', 'all')
    priority_filter = request.GET.get('priority', 'all')
    search_query = request.GET.get('search', '')
    sort_by = request.GET.get('sort', '-created_at')
    
    tickets_list = SupportTicket.objects.select_related(
        'user',
        'responded_by'
    ).all()
    
    if status_filter != 'all':
        tickets_list = tickets_list.filter(status=status_filter)
    
    if priority_filter != 'all':
        tickets_list = tickets_list.filter(priority=priority_filter)
    
    if search_query:
        tickets_list = tickets_list.filter(
            Q(subject__icontains=search_query) |
            Q(description__icontains=search_query) |
            Q(user__first_name__icontains=search_query) |
            Q(user__last_name__icontains=search_query) |
            Q(user__email__icontains=search_query) |
            Q(ticket_id__icontains=search_query)
        )
    
    valid_sorts = ['-created_at', 'created_at', '-updated_at', 'updated_at']
    if sort_by in valid_sorts:
        tickets_list = tickets_list.order_by(sort_by)
    else:
        tickets_list = tickets_list.order_by('-created_at')
    
    stats = {
        'total': SupportTicket.objects.count(),
        'opened': SupportTicket.objects.filter(status='opened').count(),
        'inprogress': SupportTicket.objects.filter(status='inprogress').count(),
        'closed': SupportTicket.objects.filter(status='closed').count(),
    }
    
    paginator = Paginator(tickets_list, 20)
    page_number = request.GET.get('page')
    tickets = paginator.get_page(page_number)
    
    # Get all admin users for assignment
    admin_users = Account.objects.filter(role='admin', is_active=True)
    
    context = {
        'tickets': tickets,
        'stats': stats,
        'current_status': status_filter,
        'current_priority': priority_filter,
        'search_query': search_query,
        'sort_by': sort_by,
        'admin_users': admin_users,
    }
    
    return render(request, 'admins/support_tickets.html', context)


@admin_required
def ticket_update_status(request, ticket_id):
    if request.method == 'POST':
        ticket = get_object_or_404(SupportTicket, id=ticket_id)
        new_status = request.POST.get('status')
        
        if new_status in ['opened', 'inprogress', 'closed']:
            ticket.status = new_status
            ticket.save()
            
            messages.success(request, f'Ticket #{ticket.ticket_id} status updated to {ticket.get_status_display()}.')
        else:
            messages.error(request, 'Invalid status.')
        
        return redirect('admins:support_tickets')
    
    return redirect('admins:support_tickets')


@admin_required
def ticket_assign(request, ticket_id):
    if request.method == 'POST':
        ticket = get_object_or_404(SupportTicket, id=ticket_id)
        admin_id = request.POST.get('admin_id')
        
        if admin_id:
            admin_user = get_object_or_404(Account, id=admin_id, role='admin')
            ticket.responded_by = admin_user
            if ticket.status == 'opened':
                ticket.status = 'inprogress'
            ticket.save()
            
            messages.success(request, f'Ticket #{ticket.ticket_id} assigned to {admin_user.get_full_name}.')
        else:
            ticket.responded_by = None
            ticket.save()
            messages.success(request, f'Ticket #{ticket.ticket_id} unassigned.')
        
        return redirect('admins:support_tickets')
    
    return redirect('admins:support_tickets')


@admin_required
def ticket_reply(request, ticket_id):
    if request.method == 'POST':
        ticket = get_object_or_404(SupportTicket, id=ticket_id)
        reply_message = request.POST.get('reply_message', '').strip()
        
        if reply_message:
            ticket.admin_response = reply_message
            ticket.responded_at = timezone.now()
            ticket.responded_by = request.user
            if ticket.status == 'opened':
                ticket.status = 'inprogress'
            ticket.save()
            
            messages.success(request, f'Reply sent for ticket #{ticket.ticket_id}.')
        else:
            messages.error(request, 'Reply message cannot be empty.')
        
        return redirect('admins:support_tickets')
    
    return redirect('admins:support_tickets')


@admin_required
def ticket_delete(request, ticket_id):
    if request.method == 'POST':
        ticket = get_object_or_404(SupportTicket, id=ticket_id)
        ticket_number = ticket.ticket_id
        ticket.delete()
        
        messages.success(request, f'Ticket #{ticket_number} has been deleted.')
        
        return redirect('admins:support_tickets')
    
    return redirect('admins:support_tickets')
