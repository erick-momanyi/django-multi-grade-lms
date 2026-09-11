from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.core.paginator import Paginator
from django.db.models import (
    Sum, Count, Q, Avg, OuterRef, Subquery, Value, IntegerField, DecimalField,
)
from django.db.models.functions import Coalesce
from django.db.models.functions import TruncMonth, TruncDay
from django.utils import timezone
from django.http import JsonResponse
from datetime import date, timedelta, datetime
from decimal import Decimal
import json

from .decorators import admin_required
from apps.instructors.models import (
    InstructorProfile, InstructorDocument, Session, Booking, Review, 
    PayoutRequest, Education, Experience
)
from apps.admins.models import PlatformSettings, DiscountCoupon, Subject, Announcement, AnnouncementRead
from apps.main.models import FAQ
from apps.users.models import Account, SupportTicket, Favorite
from apps.students.models import StudentProfile
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.conf import settings
from apps.dashboard_calendar import build_month, month_bounds, requested_month

@admin_required
def dashboard(request):
    today = timezone.now().date()
    current_month_start = today.replace(day=1)
    last_month_start = (current_month_start - timedelta(days=1)).replace(day=1)
    last_month_end = current_month_start - timedelta(days=1)
    
    total_instructors = InstructorProfile.objects.filter(is_approved=True).count()
    pending_instructors = InstructorProfile.objects.filter(is_approved=False).count()
    total_students = Account.objects.filter(role='student', is_active=True).count()
    total_sessions = Session.objects.filter(status='active').count()
    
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
    
    total_revenue = completed_bookings.aggregate(
        total=Sum('final_amount')
    )['total'] or Decimal('0.00')
    
    total_instructor_earnings = completed_bookings.aggregate(
        total=Sum('instructor_earnings')
    )['total'] or Decimal('0.00')
    
    platform_revenue = total_revenue - total_instructor_earnings
    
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
    
    pending_payouts = PayoutRequest.objects.filter(status='pending').count()
    
    pending_documents = InstructorDocument.objects.filter(status='pending').count()
    
    recent_bookings = Booking.objects.filter(
        payment_status='completed'
    ).select_related('session', 'student', 'session__instructor').order_by('-created_at')[:10]
    
    top_instructors = InstructorProfile.objects.filter(
        is_approved=True
    ).select_related('user').order_by('-rating', '-total_sessions')[:10]
    
    # Revenue is money taken, so this counts every paid booking rather than
    # only those whose session has also been delivered. Requiring both left a
    # new platform staring at an empty chart while payments were coming in.
    paid_bookings = Booking.objects.filter(payment_status='completed')

    monthly_revenue_data = []
    for i in range(6, -1, -1):
        # Step whole months. Subtracting i*30 days drifts: from a 1 March it
        # lands in January, repeating one month and skipping February.
        index = (today.year * 12 + today.month - 1) - i
        month_date = date(index // 12, index % 12 + 1, 1)
        next_index = index + 1
        next_month = date(next_index // 12, next_index % 12 + 1, 1)

        month_bookings = paid_bookings.filter(
            scheduled_date__gte=month_date,
            scheduled_date__lt=next_month,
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
    
    # Calendar: booking volume across the platform this month
    cal_year, cal_month = requested_month(request)
    _m_start, _m_end = month_bounds(cal_year, cal_month)
    _counts = {}
    for _b in Booking.objects.filter(
        scheduled_date__gte=_m_start, scheduled_date__lt=_m_end
    ).exclude(status='cancelled').only('scheduled_date'):
        _counts[_b.scheduled_date] = _counts.get(_b.scheduled_date, 0) + 1

    dashboard_calendar = build_month(cal_year, cal_month, _counts)
    _upcoming = Booking.objects.filter(
        status__in=['pending', 'confirmed'],
        scheduled_date__gte=today,
    ).select_related('session', 'session__instructor', 'student').order_by(
        'scheduled_date', 'scheduled_time')[:5]
    agenda = [{
        'date': _b.scheduled_date,
        'title': _b.session.title,
        'tag': _b.session.instructor.get_full_name,
        'tone': ['violet', 'rose', 'amber', 'mint', 'sky'][_i % 5],
        'meta': _b.scheduled_time.strftime('%I:%M %p').lstrip('0'),
        'url': reverse('admins:booking_detail', args=[_b.id]),
    } for _i, _b in enumerate(_upcoming)]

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
        'total_instructor_earnings': total_instructor_earnings,
        'pending_bookings': pending_bookings,
        'cancelled_bookings': cancelled_bookings,
        'open_support_tickets': open_support_tickets,
        'pending_payouts': pending_payouts,
        'pending_documents': pending_documents,
        'recent_bookings': recent_bookings,
        'top_instructors': top_instructors,
        'monthly_revenue_data': monthly_revenue_data,
        'booking_status_data': booking_status_data,
        'recent_reviews': recent_reviews,
        'dashboard_calendar': dashboard_calendar,
        'agenda': agenda,
    }
    
    return render(request, 'admins/dashboard.html', context)


@admin_required
def instructors(request):
    status_filter = request.GET.get('status', 'all')
    search_query = request.GET.get('search', '')
    
    # Counted with subqueries: annotating over instructor_sessions and over
    # instructor_sessions__bookings in one query makes the sessions join
    # repeat once per booking, which reported one active listing as six.
    _delivered = Booking.objects.filter(
        session__instructor=OuterRef('user_id'),
        payment_status='completed',
        status='completed',
    )
    _active = Session.objects.filter(instructor=OuterRef('user_id'), status='active')

    def _sub(qs, group, expr):
        return Coalesce(
            Subquery(qs.values(group).annotate(v=expr).values('v')[:1]),
            Value(0),
            output_field=DecimalField(max_digits=12, decimal_places=2),
        )

    instructors_list = InstructorProfile.objects.select_related('user').annotate(
        total_bookings=Coalesce(Subquery(
            _delivered.values('session__instructor').annotate(v=Count('id')).values('v')[:1],
            output_field=IntegerField()), 0),
        total_earnings=_sub(_delivered, 'session__instructor', Sum('instructor_earnings')),
        active_sessions=Coalesce(Subquery(
            _active.values('instructor').annotate(v=Count('id')).values('v')[:1],
            output_field=IntegerField()), 0)
    )
    
    if status_filter == 'approved':
        instructors_list = instructors_list.filter(is_approved=True)
    elif status_filter == 'pending':
        instructors_list = instructors_list.filter(is_approved=False)
    
    if search_query:
        instructors_list = instructors_list.filter(
            Q(user__first_name__icontains=search_query) |
            Q(user__last_name__icontains=search_query) |
            Q(user__email__icontains=search_query) |
            Q(specialization__icontains=search_query)
        )
    
    instructors_list = instructors_list.order_by('-created_at')
    
    paginator = Paginator(instructors_list, 15)
    page_number = request.GET.get('page')
    instructors = paginator.get_page(page_number)
    
    stats = {
        'total': InstructorProfile.objects.count(),
        'approved': InstructorProfile.objects.filter(is_approved=True).count(),
        'pending': InstructorProfile.objects.filter(is_approved=False).count(),
    }
    
    context = {
        'instructors': instructors,
        'stats': stats,
        'status_filter': status_filter,
        'search_query': search_query,
    }
    
    return render(request, 'admins/instructors.html', context)


@admin_required
def instructor_detail(request, instructor_id):
    instructor = get_object_or_404(
        InstructorProfile.objects.select_related('user'),
        id=instructor_id
    )
    
    completed_bookings = Booking.objects.filter(
        session__instructor=instructor.user,
        payment_status='completed',
        status='completed'
    )
    
    total_earnings = completed_bookings.aggregate(
        total=Sum('instructor_earnings')
    )['total'] or Decimal('0.00')
    
    total_bookings = completed_bookings.count()
    
    active_sessions = Session.objects.filter(
        instructor=instructor.user,
        status='active'
    ).count()
    
    total_students = Booking.objects.filter(
        session__instructor=instructor.user,
        status='completed'
    ).values('student').distinct().count()
    
    recent_bookings = Booking.objects.filter(
        session__instructor=instructor.user
    ).select_related('session', 'student').order_by('-created_at')[:10]
    
    recent_reviews = Review.objects.filter(
        instructor=instructor.user,
        is_approved=True
    ).select_related('student').order_by('-created_at')[:10]
    
    sessions = Session.objects.filter(
        instructor=instructor.user
    ).select_related('subject').order_by('-created_at')
    
    documents = InstructorDocument.objects.filter(
        instructor=instructor.user
    ).order_by('-uploaded_at')
    
    education = Education.objects.filter(user=instructor.user)
    experience = Experience.objects.filter(user=instructor.user)
    
    context = {
        'instructor': instructor,
        'total_bookings': total_bookings,
        'total_earnings': total_earnings,
        'active_sessions': active_sessions,
        'total_students': total_students,
        'recent_bookings': recent_bookings,
        'recent_reviews': recent_reviews,
        'sessions': sessions,
        'documents': documents,
        'education': education,
        'experience': experience,
    }
    
    return render(request, 'admins/instructor_detail.html', context)


@admin_required
def instructor_approve(request, instructor_id):
    if request.method == 'POST':
        instructor = get_object_or_404(InstructorProfile, id=instructor_id)
        instructor.is_approved = True
        instructor.save()
        
        messages.success(request, f'{instructor.user.get_full_name} has been approved.')
        return redirect('admins:instructors')
    
    return redirect('admins:instructors')


@admin_required
def instructor_suspend(request, instructor_id):
    if request.method == 'POST':
        instructor = get_object_or_404(InstructorProfile, id=instructor_id)
        instructor.is_approved = False
        instructor.save()
        
        messages.warning(request, f'{instructor.user.get_full_name} has been suspended.')
        return redirect('admins:instructors')
    
    return redirect('admins:instructors')


@admin_required
def instructor_delete(request, instructor_id):
    if request.method == 'POST':
        instructor = get_object_or_404(InstructorProfile, id=instructor_id)
        user = instructor.user
        name = user.get_full_name
        
        active_bookings = Booking.objects.filter(
            session__instructor=user,
            status__in=['pending', 'confirmed']
        ).count()
        
        if active_bookings > 0:
            messages.error(request, f'Cannot delete {name}. They have {active_bookings} active bookings.')
            return redirect('admins:instructors')
        
        user.delete()
        messages.success(request, f'{name} has been deleted.')
        return redirect('admins:instructors')
    
    return redirect('admins:instructors')


@admin_required
def instructor_documents(request):
    status_filter = request.GET.get('status', 'pending')
    search_query = request.GET.get('search', '')
    
    documents_list = InstructorDocument.objects.select_related(
        'instructor',
        'instructor__instructor_profile',
        'reviewed_by'
    )
    
    if status_filter != 'all':
        documents_list = documents_list.filter(status=status_filter)
    
    if search_query:
        documents_list = documents_list.filter(
            Q(instructor__first_name__icontains=search_query) |
            Q(instructor__last_name__icontains=search_query) |
            Q(instructor__email__icontains=search_query) |
            Q(document_name__icontains=search_query)
        )
    
    documents_list = documents_list.order_by('-uploaded_at')
    
    paginator = Paginator(documents_list, 20)
    page_number = request.GET.get('page')
    documents = paginator.get_page(page_number)
    
    stats = {
        'total': InstructorDocument.objects.count(),
        'pending': InstructorDocument.objects.filter(status='pending').count(),
        'approved': InstructorDocument.objects.filter(status='approved').count(),
        'rejected': InstructorDocument.objects.filter(status='rejected').count(),
    }
    
    context = {
        'documents': documents,
        'stats': stats,
        'status_filter': status_filter,
        'search_query': search_query,
    }
    
    return render(request, 'admins/instructor_documents.html', context)


@admin_required
def document_approve(request, document_id):
    if request.method == 'POST':
        document = get_object_or_404(InstructorDocument, id=document_id)
        document.status = 'approved'
        document.reviewed_by = request.user
        document.reviewed_at = timezone.now()
        document.save()
        
        messages.success(request, f'Document "{document.document_name}" has been approved.')
        return redirect('admins:instructor_documents')
    
    return redirect('admins:instructor_documents')


@admin_required
def document_reject(request, document_id):
    if request.method == 'POST':
        document = get_object_or_404(InstructorDocument, id=document_id)
        notes = request.POST.get('notes', '')
        
        document.status = 'rejected'
        document.reviewed_by = request.user
        document.reviewed_at = timezone.now()
        document.notes = notes
        document.save()
        
        messages.success(request, f'Document "{document.document_name}" has been rejected.')
        return redirect('admins:instructor_documents')
    
    return redirect('admins:instructor_documents')


@admin_required
def students(request):
    status_filter = request.GET.get('status', 'all')
    search_query = request.GET.get('search', '')
    grade_filter = request.GET.get('grade', 'all')
    
    # Three different questions, so three different filters. Counting only
    # bookings that were both paid and delivered reported nothing for a
    # student with paid sessions still ahead of them, and understated
    # lifetime spend to whatever had already been taught.
    students_list = Account.objects.filter(role='student').select_related('student_profile').annotate(
        # everything they have booked, whatever became of it
        total_bookings=Count('student_bookings', distinct=True),
        # of those, the ones actually delivered
        completed_bookings=Count(
            'student_bookings',
            filter=Q(student_bookings__status='completed'),
            distinct=True,
        ),
        # money received, which is what "lifetime spend" means
        total_spent=Sum(
            'student_bookings__final_amount',
            filter=Q(student_bookings__payment_status='completed'),
        ),
    )
    
    if status_filter == 'active':
        students_list = students_list.filter(is_active=True)
    elif status_filter == 'inactive':
        students_list = students_list.filter(is_active=False)
    
    if grade_filter != 'all':
        students_list = students_list.filter(student_profile__grade_level=grade_filter)
    
    if search_query:
        students_list = students_list.filter(
            Q(first_name__icontains=search_query) |
            Q(last_name__icontains=search_query) |
            Q(email__icontains=search_query)
        )
    
    students_list = students_list.order_by('-created_at')
    
    paginator = Paginator(students_list, 15)
    page_number = request.GET.get('page')
    students = paginator.get_page(page_number)
    
    stats = {
        'total': Account.objects.filter(role='student').count(),
        'active': Account.objects.filter(role='student', is_active=True).count(),
        'inactive': Account.objects.filter(role='student', is_active=False).count(),
    }
    
    grade_choices = StudentProfile.GRADE_LEVEL_CHOICES
    
    context = {
        'students': students,
        'stats': stats,
        'status_filter': status_filter,
        'search_query': search_query,
        'grade_filter': grade_filter,
        'grade_choices': grade_choices,
    }
    
    return render(request, 'admins/students.html', context)


@admin_required
def student_detail(request, student_id):
    student = get_object_or_404(
        Account.objects.select_related('student_profile'),
        id=student_id,
        role='student'
    )
    
    completed_bookings = Booking.objects.filter(
        student=student,
        payment_status='completed',
        status='completed'
    )
    
    total_bookings = completed_bookings.count()
    total_spent = completed_bookings.aggregate(total=Sum('final_amount'))['total'] or Decimal('0.00')
    
    pending_bookings = Booking.objects.filter(
        student=student,
        status__in=['pending', 'confirmed']
    ).count()
    
    total_reviews = Review.objects.filter(student=student).count()
    
    recent_bookings = Booking.objects.filter(
        student=student
    ).select_related('session', 'session__instructor').order_by('-created_at')[:10]
    
    recent_reviews = Review.objects.filter(
        student=student
    ).select_related('instructor').order_by('-created_at')[:10]
    
    favorite_instructors = Favorite.objects.filter(
        student=student
    ).select_related('instructor', 'instructor__instructor_profile')[:5]
    
    context = {
        'student': student,
        'total_bookings': total_bookings,
        'total_spent': total_spent,
        'pending_bookings': pending_bookings,
        'total_reviews': total_reviews,
        'recent_bookings': recent_bookings,
        'recent_reviews': recent_reviews,
        'favorite_instructors': favorite_instructors,
    }
    
    return render(request, 'admins/student_detail.html', context)


@admin_required
def student_activate(request, student_id):
    if request.method == 'POST':
        student = get_object_or_404(Account, id=student_id, role='student')
        student.is_active = True
        student.save()
        
        messages.success(request, f'{student.get_full_name} has been activated.')
        return redirect('admins:students')
    
    return redirect('admins:students')


@admin_required
def student_deactivate(request, student_id):
    if request.method == 'POST':
        student = get_object_or_404(Account, id=student_id, role='student')
        student.is_active = False
        student.save()
        
        messages.warning(request, f'{student.get_full_name} has been deactivated.')
        return redirect('admins:students')
    
    return redirect('admins:students')


@admin_required
def student_delete(request, student_id):
    if request.method == 'POST':
        student = get_object_or_404(Account, id=student_id, role='student')
        name = student.get_full_name
        
        active_bookings = Booking.objects.filter(
            student=student,
            status__in=['pending', 'confirmed']
        ).count()
        
        if active_bookings > 0:
            messages.error(request, f'Cannot delete {name}. They have {active_bookings} active bookings.')
            return redirect('admins:students')
        
        student.delete()
        messages.success(request, f'{name} has been deleted.')
        return redirect('admins:students')
    
    return redirect('admins:students')


@admin_required
def bookings(request):
    status_filter = request.GET.get('status', 'all')
    payment_filter = request.GET.get('payment', 'all')
    search_query = request.GET.get('search', '')
    date_from = request.GET.get('date_from', '')
    date_to = request.GET.get('date_to', '')

    # A single day picked from the calendar. Validated before it reaches the
    # queryset: an unparseable value raised ValidationError straight out of
    # the view rather than being ignored.
    single_date = request.GET.get('date', '')
    if single_date:
        try:
            datetime.strptime(single_date, '%Y-%m-%d')
            date_from = date_to = single_date
        except ValueError:
            single_date = ''
    
    bookings_list = Booking.objects.select_related(
        'student',
        'session',
        'session__instructor',
        'session__subject'
    )
    
    if status_filter != 'all':
        bookings_list = bookings_list.filter(status=status_filter)
    
    if payment_filter != 'all':
        bookings_list = bookings_list.filter(payment_status=payment_filter)
    
    if date_from:
        bookings_list = bookings_list.filter(scheduled_date__gte=date_from)
    if date_to:
        bookings_list = bookings_list.filter(scheduled_date__lte=date_to)
    
    if search_query:
        bookings_list = bookings_list.filter(
            Q(booking_id__icontains=search_query) |
            Q(student__first_name__icontains=search_query) |
            Q(student__last_name__icontains=search_query) |
            Q(session__instructor__first_name__icontains=search_query) |
            Q(session__instructor__last_name__icontains=search_query) |
            Q(session__title__icontains=search_query)
        )
    
    bookings_list = bookings_list.order_by('-created_at')
    
    paginator = Paginator(bookings_list, 20)
    page_number = request.GET.get('page')
    bookings = paginator.get_page(page_number)
    
    stats = {
        'total': Booking.objects.count(),
        'completed': Booking.objects.filter(status='completed').count(),
        'pending': Booking.objects.filter(status='pending').count(),
        'confirmed': Booking.objects.filter(status='confirmed').count(),
        'cancelled': Booking.objects.filter(status='cancelled').count(),
        'total_revenue': Booking.objects.filter(
            payment_status='completed',
            status='completed'
        ).aggregate(total=Sum('final_amount'))['total'] or Decimal('0.00'),
    }
    
    # Month grid over every booking, so a day can be picked off the calendar
    cal_year, cal_month = requested_month(request)
    _m_start, _m_end = month_bounds(cal_year, cal_month)
    _counts = {}
    for _d in Booking.objects.filter(
        scheduled_date__gte=_m_start, scheduled_date__lt=_m_end
    ).exclude(status='cancelled').values_list('scheduled_date', flat=True):
        _counts[_d] = _counts.get(_d, 0) + 1

    try:
        selected_date = datetime.strptime(single_date, '%Y-%m-%d').date() if single_date else None
    except ValueError:
        selected_date = None

    context = {
        'bookings': bookings,
        'stats': stats,
        'status_filter': status_filter,
        'payment_filter': payment_filter,
        'search_query': search_query,
        'date_from': date_from,
        'date_to': date_to,
        'single_date': single_date,
        'selected_date': selected_date,
        'dashboard_calendar': build_month(cal_year, cal_month, _counts),
    }

    return render(request, 'admins/bookings.html', context)


@admin_required
def booking_detail(request, booking_id):
    booking = get_object_or_404(
        Booking.objects.select_related(
            'student',
            'session',
            'session__instructor',
            'session__subject',
            'coupon',
            'cancelled_by'
        ),
        id=booking_id
    )
    
    context = {
        'booking': booking,
    }
    
    return render(request, 'admins/booking_detail.html', context)


@admin_required
def booking_cancel(request, booking_id):
    if request.method == 'POST':
        booking = get_object_or_404(Booking, id=booking_id)
        
        if booking.status in ['completed', 'cancelled']:
            messages.error(request, f'Cannot cancel a {booking.status} booking.')
            return redirect('admins:bookings')
        
        booking.status = 'cancelled'
        booking.cancelled_at = timezone.now()
        booking.cancelled_by = request.user
        booking.cancellation_reason = request.POST.get('reason', 'Cancelled by admin')
        booking.save()
        
        messages.success(request, f'Booking {booking.booking_id} has been cancelled.')
        return redirect('admins:bookings')
    
    return redirect('admins:bookings')


@admin_required
def booking_complete(request, booking_id):
    if request.method == 'POST':
        booking = get_object_or_404(Booking, id=booking_id)
        
        if booking.status != 'confirmed':
            messages.error(request, 'Only confirmed bookings can be marked as completed.')
            return redirect('admins:bookings')
        
        booking.status = 'completed'
        booking.save()
        
        messages.success(request, f'Booking {booking.booking_id} has been marked as completed.')
        return redirect('admins:bookings')
    
    return redirect('admins:bookings')


@admin_required
def sessions(request):
    status_filter = request.GET.get('status', 'all')
    search_query = request.GET.get('search', '')
    
    sessions_list = Session.objects.select_related(
        'instructor',
        'instructor__instructor_profile',
        'subject'
    )
    
    if status_filter != 'all':
        sessions_list = sessions_list.filter(status=status_filter)
    
    if search_query:
        sessions_list = sessions_list.filter(
            Q(title__icontains=search_query) |
            Q(description__icontains=search_query) |
            Q(instructor__first_name__icontains=search_query) |
            Q(instructor__last_name__icontains=search_query)
        )
    
    # A day picked off the calendar. A listing has no date of its own, so the
    # day means "running that day": sessions with a booking scheduled then.
    single_date = request.GET.get('date', '')
    selected_date = None
    if single_date:
        try:
            selected_date = datetime.strptime(single_date, '%Y-%m-%d').date()
            sessions_list = sessions_list.filter(
                bookings__scheduled_date=selected_date
            ).exclude(bookings__status='cancelled').distinct()
        except ValueError:
            single_date = ''

    sessions_list = sessions_list.order_by('-created_at')

    stats = {
        'total': Session.objects.count(),
        'active': Session.objects.filter(status='active').count(),
        'pending': Session.objects.filter(status='pending').count(),
        'inactive': Session.objects.filter(status='inactive').count(),
    }
    
    paginator = Paginator(sessions_list, 12)
    page_number = request.GET.get('page')
    sessions = paginator.get_page(page_number)
    
    subjects = Subject.objects.filter(is_active=True).order_by('name')
    
    # Days on which something is actually running
    cal_year, cal_month = requested_month(request)
    _m_start, _m_end = month_bounds(cal_year, cal_month)
    _counts = {}
    for _d in Booking.objects.filter(
        scheduled_date__gte=_m_start, scheduled_date__lt=_m_end
    ).exclude(status='cancelled').values_list('scheduled_date', flat=True):
        _counts[_d] = _counts.get(_d, 0) + 1

    context = {
        'sessions': sessions,
        'stats': stats,
        'status_filter': status_filter,
        'search_query': search_query,
        'subjects': subjects,
        'single_date': single_date,
        'selected_date': selected_date,
        'dashboard_calendar': build_month(cal_year, cal_month, _counts),
    }

    return render(request, 'admins/sessions.html', context)


@admin_required
def session_approve(request, session_id):
    if request.method == 'POST':
        session = get_object_or_404(Session, id=session_id)
        subject_id = request.POST.get('subject_id')
        
        if not subject_id:
            messages.error(request, 'Please select a subject for this session.')
            return redirect('admins:sessions')
        
        subject = get_object_or_404(Subject, id=subject_id)
        
        session.subject = subject
        session.status = 'active'
        session.save()
        
        messages.success(request, f'Session "{session.title}" has been approved.')
        return redirect('admins:sessions')
    
    return redirect('admins:sessions')


@admin_required
def session_reject(request, session_id):
    if request.method == 'POST':
        session = get_object_or_404(Session, id=session_id)
        
        if session.status != 'pending':
            messages.error(request, 'Only pending sessions can be rejected.')
            return redirect('admins:sessions')
        
        session.status = 'inactive'
        session.save()
        
        messages.success(request, f'Session "{session.title}" has been rejected.')
        return redirect('admins:sessions')
    
    return redirect('admins:sessions')


@admin_required
def session_toggle(request, session_id):
    if request.method == 'POST':
        session = get_object_or_404(Session, id=session_id)
        
        if session.status == 'active':
            session.status = 'inactive'
            status_text = 'deactivated'
        else:
            session.status = 'active'
            status_text = 'activated'
        
        session.save()
        messages.success(request, f'Session "{session.title}" has been {status_text}.')
        return redirect('admins:sessions')
    
    return redirect('admins:sessions')


@admin_required
def session_delete(request, session_id):
    if request.method == 'POST':
        session = get_object_or_404(Session, id=session_id)
        
        if session.bookings.exists():
            messages.error(request, 'Cannot delete a session with existing bookings.')
            return redirect('admins:sessions')
        
        title = session.title
        session.delete()
        
        messages.success(request, f'Session "{title}" has been deleted.')
        return redirect('admins:sessions')
    
    return redirect('admins:sessions')


@admin_required
def subjects(request):
    search_query = request.GET.get('search', '')
    status_filter = request.GET.get('status', 'all')
    
    subjects_list = Subject.objects.annotate(
        sessions_count=Count('sessions'),
        total_bookings=Count('sessions__bookings', filter=Q(sessions__bookings__status='completed'))
    )
    
    if status_filter == 'active':
        subjects_list = subjects_list.filter(is_active=True)
    elif status_filter == 'inactive':
        subjects_list = subjects_list.filter(is_active=False)
    
    if search_query:
        subjects_list = subjects_list.filter(
            Q(name__icontains=search_query) |
            Q(description__icontains=search_query)
        )
    
    subjects_list = subjects_list.order_by('name')
    
    paginator = Paginator(subjects_list, 15)
    page_number = request.GET.get('page')
    subjects = paginator.get_page(page_number)
    
    stats = {
        'total': Subject.objects.count(),
        'active': Subject.objects.filter(is_active=True).count(),
        'inactive': Subject.objects.filter(is_active=False).count(),
    }
    
    context = {
        'subjects': subjects,
        'stats': stats,
        'search_query': search_query,
        'status_filter': status_filter,
    }
    
    return render(request, 'admins/subjects.html', context)


@admin_required
def subject_create(request):
    if request.method == 'POST':
        name = request.POST.get('name')
        description = request.POST.get('description', '')
        online_hourly_student_fee = request.POST.get('online_hourly_student_fee')
        online_hourly_instructor_fee = request.POST.get('online_hourly_instructor_fee')
        in_person_hourly_student_fee = request.POST.get('in_person_hourly_student_fee')
        in_person_hourly_instructor_fee = request.POST.get('in_person_hourly_instructor_fee')
        group_discount_per_student = request.POST.get('group_discount_per_student', 0)
        max_group_discount = request.POST.get('max_group_discount', 0)
        is_active = request.POST.get('is_active') == 'on'
        
        if Subject.objects.filter(name__iexact=name).exists():
            messages.error(request, f'Subject "{name}" already exists.')
            return redirect('admins:subjects')
        
        Subject.objects.create(
            name=name,
            description=description,
            online_hourly_student_fee=online_hourly_student_fee or None,
            online_hourly_instructor_fee=online_hourly_instructor_fee or None,
            in_person_hourly_student_fee=in_person_hourly_student_fee or None,
            in_person_hourly_instructor_fee=in_person_hourly_instructor_fee or None,
            group_discount_per_student=group_discount_per_student,
            max_group_discount=max_group_discount,
            is_active=is_active,
            created_by=request.user
        )
        
        messages.success(request, f'Subject "{name}" created successfully.')
        return redirect('admins:subjects')
    
    return redirect('admins:subjects')


@admin_required
def subject_update(request, subject_id):
    subject = get_object_or_404(Subject, id=subject_id)
    
    if request.method == 'POST':
        name = request.POST.get('name')
        
        if Subject.objects.filter(name__iexact=name).exclude(id=subject_id).exists():
            messages.error(request, f'Subject "{name}" already exists.')
            return redirect('admins:subjects')
        
        subject.name = name
        subject.description = request.POST.get('description', '')
        subject.online_hourly_student_fee = request.POST.get('online_hourly_student_fee') or None
        subject.online_hourly_instructor_fee = request.POST.get('online_hourly_instructor_fee') or None
        subject.in_person_hourly_student_fee = request.POST.get('in_person_hourly_student_fee') or None
        subject.in_person_hourly_instructor_fee = request.POST.get('in_person_hourly_instructor_fee') or None
        subject.group_discount_per_student = request.POST.get('group_discount_per_student', 0)
        subject.max_group_discount = request.POST.get('max_group_discount', 0)
        subject.is_active = request.POST.get('is_active') == 'on'
        subject.save()
        
        messages.success(request, f'Subject "{subject.name}" updated successfully.')
        return redirect('admins:subjects')
    
    return redirect('admins:subjects')


@admin_required
def subject_toggle(request, subject_id):
    if request.method == 'POST':
        subject = get_object_or_404(Subject, id=subject_id)
        subject.is_active = not subject.is_active
        subject.save()
        
        status = "activated" if subject.is_active else "deactivated"
        messages.success(request, f'Subject "{subject.name}" has been {status}.')
        return redirect('admins:subjects')
    
    return redirect('admins:subjects')


@admin_required
def subject_delete(request, subject_id):
    if request.method == 'POST':
        subject = get_object_or_404(Subject, id=subject_id)
        
        if subject.sessions.exists():
            messages.error(request, 'Cannot delete a subject with existing sessions.')
            return redirect('admins:subjects')
        
        name = subject.name
        subject.delete()
        
        messages.success(request, f'Subject "{name}" has been deleted.')
        return redirect('admins:subjects')
    
    return redirect('admins:subjects')


@admin_required
def payouts(request):
    status_filter = request.GET.get('status', 'all')
    search_query = request.GET.get('search', '')
    sort_by = request.GET.get('sort', '-created_at')
    
    payouts_list = PayoutRequest.objects.select_related(
        'instructor',
        'instructor__instructor_profile',
        'processed_by'
    )
    
    if status_filter != 'all':
        payouts_list = payouts_list.filter(status=status_filter)
    
    if search_query:
        payouts_list = payouts_list.filter(
            Q(instructor__first_name__icontains=search_query) |
            Q(instructor__last_name__icontains=search_query) |
            Q(instructor__email__icontains=search_query)
        )
    
    # Apply sorting
    payouts_list = payouts_list.order_by(sort_by)
    
    # Calculate stats with amounts
    stats = {
        'total': PayoutRequest.objects.count(),
        'total_amount': PayoutRequest.objects.aggregate(
            total=Sum('amount')
        )['total'] or Decimal('0.00'),
        
        'pending': PayoutRequest.objects.filter(status='pending').count(),
        'pending_amount': PayoutRequest.objects.filter(status='pending').aggregate(
            total=Sum('amount')
        )['total'] or Decimal('0.00'),
        
        'processing': PayoutRequest.objects.filter(status='processing').count(),
        'processing_amount': PayoutRequest.objects.filter(status='processing').aggregate(
            total=Sum('amount')
        )['total'] or Decimal('0.00'),
        
        'completed': PayoutRequest.objects.filter(status='completed').count(),
        'completed_amount': PayoutRequest.objects.filter(status='completed').aggregate(
            total=Sum('amount')
        )['total'] or Decimal('0.00'),
        
        'rejected': PayoutRequest.objects.filter(status='rejected').count(),
        'rejected_amount': PayoutRequest.objects.filter(status='rejected').aggregate(
            total=Sum('amount')
        )['total'] or Decimal('0.00'),
    }
    
    paginator = Paginator(payouts_list, 20)
    page_number = request.GET.get('page')
    payouts = paginator.get_page(page_number)
    
    context = {
        'payouts': payouts,
        'stats': stats,
        'status_filter': status_filter,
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
        
        payout.status = 'rejected'
        payout.processed_at = timezone.now()
        payout.processed_by = request.user
        payout.notes = request.POST.get('reason', '')
        payout.save()
        
        messages.success(request, f'Payout request from {payout.instructor.get_full_name} has been rejected.')
        return redirect('admins:payouts')
    
    return redirect('admins:payouts')


@admin_required
def coupons(request):
    status_filter = request.GET.get('status', 'all')
    search_query = request.GET.get('search', '')
    
    coupons_list = DiscountCoupon.objects.select_related('created_by')
    
    now = timezone.now()
    if status_filter == 'active':
        coupons_list = coupons_list.filter(is_active=True, valid_until__gte=now)
    elif status_filter == 'inactive':
        coupons_list = coupons_list.filter(is_active=False)
    elif status_filter == 'expired':
        coupons_list = coupons_list.filter(valid_until__lt=now)
    
    if search_query:
        coupons_list = coupons_list.filter(code__icontains=search_query)
    
    coupons_list = coupons_list.order_by('-created_at')
    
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
        'status_filter': status_filter,
        'search_query': search_query,
    }
    
    return render(request, 'admins/coupons.html', context)


@admin_required
def coupon_create(request):
    if request.method == 'POST':
        code = request.POST.get('code', '').upper().strip()
        
        if DiscountCoupon.objects.filter(code=code).exists():
            messages.error(request, f'Coupon code "{code}" already exists.')
            return redirect('admins:coupons')
        
        DiscountCoupon.objects.create(
            code=code,
            discount_type=request.POST.get('discount_type'),
            discount_value=request.POST.get('discount_value'),
            valid_from=request.POST.get('valid_from'),
            valid_until=request.POST.get('valid_until'),
            max_uses=request.POST.get('max_uses') or None,
            min_amount=request.POST.get('min_amount', 0),
            is_active=request.POST.get('is_active') == 'on',
            created_by=request.user
        )
        
        messages.success(request, f'Coupon "{code}" created successfully.')
        return redirect('admins:coupons')
    
    return redirect('admins:coupons')


@admin_required
def coupon_update(request, coupon_id):
    coupon = get_object_or_404(DiscountCoupon, id=coupon_id)
    
    if request.method == 'POST':
        code = request.POST.get('code', '').upper().strip()
        
        if code != coupon.code and DiscountCoupon.objects.filter(code=code).exists():
            messages.error(request, f'Coupon code "{code}" already exists.')
            return redirect('admins:coupons')
        
        coupon.code = code
        coupon.discount_type = request.POST.get('discount_type')
        coupon.discount_value = request.POST.get('discount_value')
        coupon.valid_from = request.POST.get('valid_from')
        coupon.valid_until = request.POST.get('valid_until')
        coupon.max_uses = request.POST.get('max_uses') or None
        coupon.min_amount = request.POST.get('min_amount', 0)
        coupon.is_active = request.POST.get('is_active') == 'on'
        coupon.save()
        
        messages.success(request, f'Coupon "{code}" updated successfully.')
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
    
    reviews_list = Review.objects.select_related(
        'student',
        'instructor',
        'booking',
        'booking__session'
    )
    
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
        'status_filter': status_filter,
        'rating_filter': rating_filter,
        'search_query': search_query,
    }
    
    return render(request, 'admins/reviews.html', context)


@admin_required
def review_approve(request, review_id):
    if request.method == 'POST':
        review = get_object_or_404(Review, id=review_id)
        review.is_approved = True
        review.is_flagged = False
        review.save()
        
        review.instructor.instructor_profile.update_rating()
        
        messages.success(request, 'Review has been approved.')
        return redirect('admins:reviews')
    
    return redirect('admins:reviews')


@admin_required
def review_flag(request, review_id):
    if request.method == 'POST':
        review = get_object_or_404(Review, id=review_id)
        review.is_flagged = True
        review.is_approved = False
        review.save()
        
        review.instructor.instructor_profile.update_rating()
        
        messages.success(request, 'Review has been flagged.')
        return redirect('admins:reviews')
    
    return redirect('admins:reviews')


@admin_required
def review_delete(request, review_id):
    if request.method == 'POST':
        review = get_object_or_404(Review, id=review_id)
        instructor = review.instructor
        review.delete()
        
        instructor.instructor_profile.update_rating()
        
        messages.success(request, 'Review has been deleted.')
        return redirect('admins:reviews')
    
    return redirect('admins:reviews')


@admin_required
def support_tickets(request):
    status_filter = request.GET.get('status', 'all')
    priority_filter = request.GET.get('priority', 'all')
    search_query = request.GET.get('search', '')
    
    tickets_list = SupportTicket.objects.select_related('user', 'responded_by')
    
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
            Q(ticket_id__icontains=search_query)
        )
    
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
    
    context = {
        'tickets': tickets,
        'stats': stats,
        'status_filter': status_filter,
        'priority_filter': priority_filter,
        'search_query': search_query,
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
            messages.success(request, f'Ticket #{ticket.ticket_id} status updated.')
        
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


@admin_required
def admins_settings(request):
    if request.method == 'POST':
        user = request.user
        
        user.first_name = request.POST.get('first_name')
        user.last_name = request.POST.get('last_name')
        user.phone = request.POST.get('phone')
        
        gender = request.POST.get('gender')
        if gender:
            user.gender = int(gender)
        
        date_of_birth = request.POST.get('date_of_birth')
        if date_of_birth:
            user.date_of_birth = date_of_birth
        
        user.location = request.POST.get('location')
        user.bio = request.POST.get('bio')
        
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
        update_session_auth_hash(request, request.user)
        
        messages.success(request, 'Password changed successfully!')
        return redirect('admins:settings_security')
    
    context = {
        'active_tab': 'security'
    }
    return render(request, 'admins/settings.html', context)


@admin_required
def settings_platform(request):
    platform_settings = PlatformSettings.get_settings()
    
    if request.method == 'POST':
        platform_settings.minimum_payout_amount = Decimal(request.POST.get('minimum_payout_amount', 50))
        platform_settings.max_students_per_booking = int(request.POST.get('max_students_per_booking', 10))
        platform_settings.booking_cancellation_hours = int(request.POST.get('booking_cancellation_hours', 24))
        platform_settings.session_approval_required = 'session_approval_required' in request.POST
        platform_settings.instructor_approval_required = 'instructor_approval_required' in request.POST
        platform_settings.allow_group_bookings = 'allow_group_bookings' in request.POST
        platform_settings.site_maintenance_mode = 'site_maintenance_mode' in request.POST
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
    faqs = FAQ.objects.all().order_by('order', 'id')
    
    context = {
        'active_tab': 'faqs',
        'faqs': faqs,
    }
    return render(request, 'admins/settings.html', context)


@admin_required
def add_faq(request):
    if request.method == 'POST':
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
    
    return redirect('admins:settings_faqs')


@admin_required
def edit_faq(request, faq_id):
    if request.method == 'POST':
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
    
    return redirect('admins:settings_faqs')


@admin_required
def toggle_faq_status(request, faq_id):
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            faq = get_object_or_404(FAQ, id=faq_id)
            faq.is_active = data.get('is_active', False)
            faq.save()
            return JsonResponse({'success': True})
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)})
    
    return JsonResponse({'success': False, 'error': 'Invalid request'})


@admin_required
def delete_faq(request, faq_id):
    if request.method == 'POST':
        try:
            faq = get_object_or_404(FAQ, id=faq_id)
            faq.delete()
            return JsonResponse({'success': True})
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)})
    
    return JsonResponse({'success': False, 'error': 'Invalid request'})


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
    
    return JsonResponse({'success': False, 'error': 'Invalid request'})


@admin_required
def announcements_list(request):
    status_filter = request.GET.get('status', 'all')
    search_query = request.GET.get('search', '')
    now = timezone.now()

    announcements = Announcement.objects.annotate(
        read_count=Count('reads')
    )

    if status_filter == 'active':
        announcements = announcements.filter(is_active=True, expires_at__gt=now)
    elif status_filter == 'expired':
        announcements = announcements.filter(expires_at__lte=now)

    if search_query:
        announcements = announcements.filter(
            Q(title__icontains=search_query) | Q(content__icontains=search_query)
        )

    announcements = announcements.order_by('-created_at')

    # Pagination
    paginator = Paginator(announcements, 15)
    page = request.GET.get('page')
    announcements = paginator.get_page(page)

    # Stats
    expiring_soon = now + timedelta(days=7)
    
    stats = {
        'total': Announcement.objects.count(),
        'active': Announcement.objects.filter(is_active=True, expires_at__gt=now).count(),
        'expiring_soon': Announcement.objects.filter(
            is_active=True, 
            expires_at__gt=now,
            expires_at__lte=expiring_soon
        ).count(),
        'expired': Announcement.objects.filter(expires_at__lte=now).count(),
    }
    
    # Default expiry (30 days from now)
    default_expiry = timezone.now() + timedelta(days=30)
    
    context = {
        'announcements': announcements,
        'stats': stats,
        'default_expiry': default_expiry,
        'current_status': status_filter,
        'search_query': search_query,
    }
    
    return render(request, 'admins/announcements.html', context)


@admin_required
def create_announcement(request):
    if request.method == 'POST':
        title = request.POST.get('title')
        content = request.POST.get('content')
        target_audience = request.POST.get('target_audience')
        priority = request.POST.get('priority', 'medium')
        expires_at = request.POST.get('expires_at')
        send_email = request.POST.get('send_email') == 'on'
        
        # Parse expiry date or use default
        if expires_at:
            from django.utils.dateparse import parse_datetime
            expires_at = parse_datetime(expires_at)
        else:
            expires_at = timezone.now() + timedelta(days=30)
        
        # Create announcement
        announcement = Announcement.objects.create(
            title=title,
            content=content,
            target_audience=target_audience,
            priority=priority,
            expires_at=expires_at,
            send_email=send_email,
            created_by=request.user
        )
        
        # Send emails if requested
        if send_email:
            send_announcement_emails(announcement)
        
        messages.success(request, 'Announcement created successfully!')
    
    return redirect('admins:announcements')

@admin_required
def edit_announcement(request, announcement_id):
    if request.method == 'POST':
        announcement = get_object_or_404(Announcement, id=announcement_id)
        
        title = request.POST.get('title')
        content = request.POST.get('content')
        target_audience = request.POST.get('target_audience')
        priority = request.POST.get('priority', 'medium')
        expires_at = request.POST.get('expires_at')
        is_active = request.POST.get('is_active') == '1'
        
        if expires_at:
            from django.utils.dateparse import parse_datetime
            expires_at = parse_datetime(expires_at)
        
        announcement.title = title
        announcement.content = content
        announcement.target_audience = target_audience
        announcement.priority = priority
        announcement.is_active = is_active
        if expires_at:
            announcement.expires_at = expires_at
        announcement.save()
        
        messages.success(request, 'Announcement updated successfully!')
        return redirect('admins:announcements')
    
    return redirect('admins:announcements')


@admin_required
def view_announcement(request, announcement_id):
    announcement = get_object_or_404(Announcement, id=announcement_id)
    
    data = {
        'title': announcement.title,
        'content': announcement.content,
        'target_audience': announcement.get_target_audience_display(),
        'priority': announcement.get_priority_display(),
        'created_at': announcement.created_at.strftime('%B %d, %Y at %I:%M %p'),
        'expires_at': announcement.expires_at.strftime('%B %d, %Y at %I:%M %p'),
        'read_count': announcement.reads.count(),
    }
    
    return JsonResponse(data)


@admin_required
def toggle_announcement_status(request, announcement_id):
    if request.method == 'POST':
        announcement = get_object_or_404(Announcement, id=announcement_id)
        announcement.is_active = not announcement.is_active
        announcement.save()
        
        return JsonResponse({'success': True})
    
    return JsonResponse({'success': False})


@admin_required
def delete_announcement(request, announcement_id):
    if request.method == 'POST':
        announcement = get_object_or_404(Announcement, id=announcement_id)
        announcement.delete()
        
        return JsonResponse({'success': True})
    
    return JsonResponse({'success': False})


def send_announcement_emails(announcement):
    try:
        # Get recipients based on target audience
        if announcement.target_audience == 'all':
            recipients = Account.objects.filter(is_active=True)
        elif announcement.target_audience == 'students':
            recipients = Account.objects.filter(role='student', is_active=True)
        elif announcement.target_audience == 'instructors':
            recipients = Account.objects.filter(role='instructor', is_active=True)
        else:
            recipients = Account.objects.none()
        
        # Get site URL
        site_url = settings.SITE_URL if hasattr(settings, 'SITE_URL') else 'http://localhost:8000'
        
        # Prepare email
        subject = f"📢 {announcement.title}"
        
        # Send emails in batches
        email_list = list(recipients.values_list('email', flat=True))
        
        for email in email_list:
            html_message = render_to_string('emails/announcement.html', {
                'announcement': announcement,
                'site_url': site_url,
            })
            
            send_mail(
                subject=subject,
                message=announcement.content,  # Plain text version
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[email],
                html_message=html_message,
                fail_silently=True,
            )
        
        # Mark as sent
        announcement.email_sent = True
        announcement.email_sent_at = timezone.now()
        announcement.save()
        
    except Exception as e:
        print(f"Error sending announcement emails: {e}")


# Mark announcement as read
def mark_announcement_read(request, announcement_id):
    if request.user.is_authenticated:
        announcement = get_object_or_404(Announcement, id=announcement_id)
        AnnouncementRead.objects.get_or_create(
            announcement=announcement,
            user=request.user
        )
        return JsonResponse({'success': True})
    
    return JsonResponse({'success': False})
