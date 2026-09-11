from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import HttpResponse, JsonResponse
from django.db.models import Count, Sum, Avg, Q
from django.utils import timezone
from datetime import datetime
from decimal import Decimal
from apps.users.decorators import instructor_required
from apps.instructors.models import (
    Session, Booking, InstructorProfile, PayoutRequest, Education, Experience, 
    Availability, Review, InstructorDocument
)
from apps.admins.models import PlatformSettings, Subject, AnnouncementRead, Announcement
from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger
from apps.users.models import Account
from apps.users.models import SupportTicket
import json, os
from django.views.decorators.http import require_POST
from django.contrib.auth import update_session_auth_hash
from django.urls import reverse
from django.core.mail import EmailMultiAlternatives
from apps.calendar_links import booking_window
from django.template.loader import render_to_string
from django.utils.html import strip_tags
from django.conf import settings
import logging
from apps.dashboard_calendar import build_month, month_bounds, requested_month


logger = logging.getLogger(__name__)


@instructor_required
def instructor_dashboard(request):
    user = request.user
    
    start_date = request.GET.get('start_date')
    end_date = request.GET.get('end_date')
    
    if start_date and end_date:
        try:
            start_date = datetime.strptime(start_date, '%Y-%m-%d').date()
            end_date = datetime.strptime(end_date, '%Y-%m-%d').date()
        except ValueError:
            start_date = None
            end_date = None
    
    if not start_date or not end_date:
        today = timezone.now().date()
        start_date = today.replace(day=1)
        end_date = today
    
    instructor_profile = user.instructor_profile
    
    stats = {
        'enrolled_students': instructor_profile.get_total_students_taught(),
        'active_sessions': instructor_profile.get_active_sessions_count(),
        'completed_sessions': instructor_profile.get_completed_bookings_count(),
        'total_students': instructor_profile.get_unique_students_count(),
        'total_sessions': Session.objects.filter(instructor=user).count(),
        'total_earnings': instructor_profile.get_total_earnings(),
    }
    
    all_sessions = Session.objects.filter(instructor=user)
    recent_sessions = []
    for session in all_sessions.order_by('-created_at')[:5]:
        enrolled_count = Booking.objects.filter(
            session=session,
            status__in=['confirmed', 'completed']
        ).aggregate(total=Sum('num_students'))['total'] or 0
        
        session.enrolled_count = enrolled_count
        recent_sessions.append(session)
    
    current_year = timezone.now().year
    
    if instructor_profile:
        monthly_earnings_data = instructor_profile.get_monthly_earnings(current_year)
        monthly_data = []
        for item in monthly_earnings_data:
            month_date = item['month'].date() if hasattr(item['month'], 'date') else item['month']
            if start_date <= month_date <= end_date:
                monthly_data.append({
                    'month': item['month'].strftime('%B'),
                    'earnings': float(item['earnings'])
                })
    else:
        monthly_data = []
    
    all_months = ['January', 'February', 'March', 'April', 'May', 'June', 
                  'July', 'August', 'September', 'October', 'November', 'December']
    earnings_dict = {item['month']: item['earnings'] for item in monthly_data}
    
    chart_data = {
        'months': all_months,
        'earnings': [earnings_dict.get(month, 0) for month in all_months]
    }
    
    # Calendar: the days this month the instructor is teaching
    cal_year, cal_month = requested_month(request)
    _m_start, _m_end = month_bounds(cal_year, cal_month)
    _counts = {}
    for _b in Booking.objects.filter(
        session__instructor=user, scheduled_date__gte=_m_start, scheduled_date__lt=_m_end
    ).exclude(status='cancelled').only('scheduled_date'):
        _counts[_b.scheduled_date] = _counts.get(_b.scheduled_date, 0) + 1

    dashboard_calendar = build_month(cal_year, cal_month, _counts)
    _upcoming = Booking.objects.filter(
        session__instructor=user,
        status__in=['pending', 'confirmed'],
        scheduled_date__gte=timezone.localdate(),
    ).select_related('session', 'session__subject', 'student').order_by(
        'scheduled_date', 'scheduled_time')[:5]
    agenda = [{
        'date': _b.scheduled_date,
        'title': _b.session.title,
        'tag': _b.student.get_full_name,
        'tone': ['violet', 'rose', 'amber', 'mint', 'sky'][_i % 5],
        'meta': _b.scheduled_time.strftime('%I:%M %p').lstrip('0'),
        'url': reverse('instructors:booking_detail', args=[_b.booking_id]),
    } for _i, _b in enumerate(_upcoming)]

    context = {
        'stats': stats,
        'recent_sessions': recent_sessions,
        'chart_data': json.dumps(chart_data),
        'start_date': start_date.strftime('%d/%m/%Y'),
        'end_date': end_date.strftime('%d/%m/%Y'),
        'current_year': current_year,
        'dashboard_calendar': dashboard_calendar,
        'agenda': agenda,
    }
    
    return render(request, 'instructors/dashboard.html', context)


def pending_approval(request):
    if not request.user.is_authenticated:
        return redirect('users:login')
    
    if request.user.role != 'instructor':
        messages.error(request, 'Access denied.')
        return redirect('main:home')
    
    try:
        if request.user.instructor_profile.is_approved:
            return redirect('instructors:dashboard')
    except AttributeError:
        messages.error(request, 'Instructor profile not found. Please contact support.')
        return redirect('main:home')
    
    context = {
        'user': request.user,
    }
    return render(request, 'instructors/pending_approval.html', context)

@instructor_required
def instructor_profile(request):
    user = request.user
    
    try:
        instructor_profile = user.instructor_profile
    except InstructorProfile.DoesNotExist:
        instructor_profile = None
    
    if instructor_profile:
        stats = {
            'total_sessions': Session.objects.filter(instructor=user).count(),
            'completed_bookings': instructor_profile.get_completed_bookings_count(),
            'total_students': instructor_profile.get_unique_students_count(),
            'total_earnings': instructor_profile.get_total_earnings(),
        }
    else:
        stats = {
            'total_sessions': 0,
            'completed_bookings': 0,
            'total_students': 0,
            'total_earnings': Decimal('0.00'),
        }
    
    context = {
        'instructor_profile': instructor_profile,
        'stats': stats,
    }
    
    return render(request, 'instructors/profile.html', context)

@instructor_required
def instructor_sessions(request):
    user = request.user
    current_status = request.GET.get('status', 'active')
    
    all_sessions = Session.objects.filter(instructor=user)
    
    stats = {
        'active': all_sessions.filter(status='active').count(),
        'pending': all_sessions.filter(status='pending').count(),
        'inactive': all_sessions.filter(status='inactive').count(),
        'total': all_sessions.count(),
    }
    
    if current_status in ['active', 'pending', 'inactive']:
        sessions_list = all_sessions.filter(status=current_status)
    else:
        sessions_list = all_sessions.filter(status='active')
        current_status = 'active'
    
    sessions_list = sessions_list.annotate(
        enrolled_count=Count('bookings', filter=Q(bookings__status__in=['confirmed', 'completed']))
    ).order_by('-created_at')
    
    paginator = Paginator(sessions_list, 9)
    page_number = request.GET.get('page', 1)
    
    try:
        sessions = paginator.page(page_number)
    except PageNotAnInteger:
        sessions = paginator.page(1)
    except EmptyPage:
        sessions = paginator.page(paginator.num_pages)
    
    context = {
        'sessions': sessions,
        'stats': stats,
        'current_status': current_status,
    }
    
    return render(request, 'instructors/sessions.html', context)

@instructor_required
def add_session(request):
    if request.method == 'POST':
        try:
            title = request.POST.get('title')
            description = request.POST.get('description')
            available_session_types = request.POST.getlist('session_types')
            cover_image = request.FILES.get('cover_image')
            
            if not all([title, description, available_session_types]):
                messages.error(request, 'Please fill in all required fields.')
                return redirect('instructors:add_session')
                
            session_types_str = ','.join(available_session_types)
            
            settings = PlatformSettings.get_settings()
            status = 'pending' if settings.session_approval_required else 'active'
            
            session = Session.objects.create(
                instructor=request.user,
                title=title,
                description=description,
                available_session_types=session_types_str,
                status=status
            )
            
            if cover_image:
                session.cover_image = cover_image
                session.save()
            
            if status == 'pending':
                messages.success(request, 'Session created successfully! Waiting for admin approval.')
            else:
                messages.success(request, 'Session created successfully!')
            return redirect('instructors:sessions')
            
        except Exception as e:
            messages.error(request, f'Error creating session: {str(e)}')
            return redirect('instructors:add_session')
    
    context = {
        'page_title': 'Add New Session',
    }
    return render(request, 'instructors/add_session.html', context)

@instructor_required
def edit_session(request, session_id):
    session = get_object_or_404(Session, id=session_id, instructor=request.user)
    
    if request.method == 'POST':
        try:
            session.title = request.POST.get('title')
            session.description = request.POST.get('description')
            
            available_session_types = request.POST.getlist('session_types')
            if available_session_types:
                session.available_session_types = ','.join(available_session_types)
            
            remove_image = request.POST.get('remove_image') == 'true'
            if remove_image and session.cover_image:
                session.cover_image.delete(save=False)
                session.cover_image = None
            
            cover_image = request.FILES.get('cover_image')
            if cover_image:
                if session.cover_image:
                    session.cover_image.delete(save=False)
                session.cover_image = cover_image
            
            session.status = 'pending'
            session.save()
            
            messages.success(request, 'Session updated successfully! Status is currently pending awaiting approval.')
            return redirect('instructors:sessions')
            
        except Exception as e:
            messages.error(request, f'Error updating session: {str(e)}')
    
    context = {
        'session': session,
        'page_title': 'Edit Session',
    }
    return render(request, 'instructors/add_session.html', context)

@instructor_required
def delete_session(request, session_id):
    session = get_object_or_404(Session, id=session_id, instructor=request.user)
    
    if request.method == 'POST':
        has_bookings = session.bookings.filter(status__in=['confirmed', 'pending']).exists()
        
        if has_bookings:
            messages.error(request, 'Cannot delete session with active bookings. Please set it to inactive instead.')
            return redirect('instructors:sessions')
        
        if session.cover_image:
            session.cover_image.delete(save=False)
        
        session.delete()
        messages.success(request, 'Session deleted successfully!')
    
    return redirect('instructors:sessions')

@instructor_required
def students(request):
    user = request.user
    search_query = request.GET.get('search', '')
    
    students_list = Account.objects.filter(
        role='student',
        student_bookings__session__instructor=user
    ).distinct().annotate(
        bookings_count=Count('student_bookings', filter=Q(student_bookings__session__instructor=user))
    ).order_by('-created_at')
    
    if search_query:
        students_list = students_list.filter(
            Q(first_name__icontains=search_query) |
            Q(last_name__icontains=search_query) |
            Q(email__icontains=search_query)
        )
    
    paginator = Paginator(students_list, 9)
    page = request.GET.get('page')
    
    try:
        students = paginator.page(page)
    except PageNotAnInteger:
        students = paginator.page(1)
    except EmptyPage:
        students = paginator.page(paginator.num_pages)
    
    context = {
        'students': students,
        'search_query': search_query,
    }
    
    return render(request, 'instructors/students.html', context)

@instructor_required
def students_grid(request):
    user = request.user
    search_query = request.GET.get('search', '')
    
    students_list = Account.objects.filter(
        role='student',
        student_bookings__session__instructor=user
    ).distinct().annotate(
        bookings_count=Count('student_bookings', filter=Q(student_bookings__session__instructor=user))
    ).order_by('-created_at')
    
    if search_query:
        students_list = students_list.filter(
            Q(first_name__icontains=search_query) |
            Q(last_name__icontains=search_query) |
            Q(email__icontains=search_query)
        )
    
    paginator = Paginator(students_list, 15)
    page = request.GET.get('page')
    
    try:
        students = paginator.page(page)
    except PageNotAnInteger:
        students = paginator.page(1)
    except EmptyPage:
        students = paginator.page(paginator.num_pages)
    
    context = {
        'students': students,
        'search_query': search_query,
    }
    
    return render(request, 'instructors/students_list.html', context)

@instructor_required
def student_detail(request, student_id):
    user = request.user
    
    student = get_object_or_404(
        Account,
        id=student_id,
        role='student',
    )
    
    bookings = Booking.objects.filter(
        student=student,
        session__instructor=user
    ).select_related('session', 'session__subject').order_by('-scheduled_date')
    
    total_bookings = bookings.count()
    completed_bookings = bookings.filter(status='completed').count()
    total_spent = bookings.filter(
        payment_status='completed'
    ).aggregate(total=Sum('final_amount'))['total'] or Decimal('0.00')
    
    context = {
        'student': student,
        'bookings': bookings,
        'total_bookings': total_bookings,
        'completed_bookings': completed_bookings,
        'total_spent': total_spent,
    }
    
    return render(request, 'instructors/student_detail.html', context)

@instructor_required
def earnings(request):
    user = request.user
    
    start_date = request.GET.get('start_date')
    end_date = request.GET.get('end_date')
    year = request.GET.get('year')
    
    today = timezone.now().date()
    current_year = timezone.now().year
    
    if not start_date or not end_date:
        start_date = today.replace(day=1)
        end_date = today
    else:
        start_date = datetime.strptime(start_date, '%Y-%m-%d').date()
        end_date = datetime.strptime(end_date, '%Y-%m-%d').date()
    
    if not year:
        year = current_year
    else:
        year = int(year)
    
    instructor_profile = user.instructor_profile
    
    if instructor_profile:
        total_earnings = instructor_profile.get_total_earnings()
        total_students = instructor_profile.get_total_students_taught()
        
        monthly_earnings_data = instructor_profile.get_monthly_earnings(year)
        monthly_data = []
        for item in monthly_earnings_data:
            monthly_data.append({
                'month': item['month'].strftime('%B'),
                'earnings': float(item['earnings'])
            })
    else:
        total_earnings = Decimal('0.00')
        total_students = 0
        monthly_data = []
    
    all_bookings = Booking.objects.filter(
        session__instructor=user,
        payment_status='completed',
        status='completed'
    ).select_related('session', 'session__subject', 'student').order_by('-scheduled_date')
    
    context = {
        'total_earnings': total_earnings,
        'rating': instructor_profile.rating if instructor_profile else 0,
        'total_students': total_students,
        'monthly_data': monthly_data,
        'all_bookings': all_bookings,
        'start_date': start_date,
        'end_date': end_date,
        'selected_year': year,
    }
    
    return render(request, 'instructors/earnings.html', context)

@instructor_required
def payout(request):
    user = request.user
    settings = PlatformSettings.get_settings()
    
    try:
        instructor_profile = user.instructor_profile
        available_balance = instructor_profile.get_available_balance()
        total_earnings = instructor_profile.get_total_earnings()
    except InstructorProfile.DoesNotExist:
        available_balance = Decimal('0.00')
        total_earnings = Decimal('0.00')
    
    paid_out = PayoutRequest.objects.filter(
        instructor=user,
        status='completed'
    ).aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
    
    status_filter = request.GET.get('status')
    search_query = request.GET.get('search', '')
    
    payouts_list = PayoutRequest.objects.filter(instructor=user)
    
    if status_filter:
        payouts_list = payouts_list.filter(status=status_filter)
    
    if search_query:
        payouts_list = payouts_list.filter(
            Q(notes__icontains=search_query) |
            Q(amount__icontains=search_query)
        )
    
    payouts_list = payouts_list.order_by('-created_at')
    
    paginator = Paginator(payouts_list, 10)
    page = request.GET.get('page')
    
    try:
        payouts = paginator.page(page)
    except PageNotAnInteger:
        payouts = paginator.page(1)
    except EmptyPage:
        payouts = paginator.page(paginator.num_pages)
    
    try:
        instructor_profile = user.instructor_profile
        has_stripe_account = instructor_profile.has_stripe_connected()
    except InstructorProfile.DoesNotExist:
        has_stripe_account = False
    
    context = {
        'available_balance': available_balance,
        'total_earnings': total_earnings,
        'paid_out': paid_out,
        'payouts': payouts,
        'has_stripe_account': has_stripe_account,
        'status_filter': status_filter,
        'search_query': search_query,
        'minimum_payout': settings.minimum_payout_amount,
    }
    
    return render(request, 'instructors/payout.html', context)

@instructor_required
def request_payout(request):
    if request.method == 'POST':
        amount = request.POST.get('amount')
        settings = PlatformSettings.get_settings()
        
        try:
            amount = Decimal(amount)
            
            if amount < settings.minimum_payout_amount:
                messages.error(request, f'Minimum withdrawal amount is ${settings.minimum_payout_amount}.')
                return redirect('instructors:payout')
            
            try:
                instructor_profile = request.user.instructor_profile
                available_balance = instructor_profile.get_available_balance()
            except InstructorProfile.DoesNotExist:
                messages.error(request, 'Instructor profile not found.')
                return redirect('instructors:payout')
            
            if amount > available_balance:
                messages.error(request, f'Insufficient balance. Available: ${available_balance}')
                return redirect('instructors:payout')
            
            if not instructor_profile.has_stripe_connected():
                messages.error(request, 'Please setup your payment method first.')
                return redirect('instructors:payout')
            
            PayoutRequest.objects.create(
                instructor=request.user,
                amount=amount,
                status='pending'
            )
            
            messages.success(request, 'Payout request submitted successfully!')
            return redirect('instructors:payout')
            
        except (ValueError, TypeError):
            messages.error(request, 'Invalid amount.')
            return redirect('instructors:payout')
    
    return redirect('instructors:payout')

@instructor_required
def statements(request):
    user = request.user
    
    status_filter = request.GET.get('status')
    payment_method_filter = request.GET.get('payment_method')
    search_query = request.GET.get('search', '')
    
    bookings_list = Booking.objects.filter(
        session__instructor=user,
        payment_status='completed'
    ).select_related('session', 'session__subject', 'student', 'coupon')
    
    if status_filter:
        bookings_list = bookings_list.filter(status=status_filter)
    
    if payment_method_filter:
        bookings_list = bookings_list.filter(payment_method__icontains=payment_method_filter)
    
    if search_query:
        bookings_list = bookings_list.filter(
            Q(booking_id__icontains=search_query) |
            Q(session__title__icontains=search_query) |
            Q(student__first_name__icontains=search_query) |
            Q(student__last_name__icontains=search_query)
        )
    
    bookings_list = bookings_list.order_by('-scheduled_date')
    
    paginator = Paginator(bookings_list, 10)
    page = request.GET.get('page')
    
    try:
        bookings = paginator.page(page)
    except PageNotAnInteger:
        bookings = paginator.page(1)
    except EmptyPage:
        bookings = paginator.page(paginator.num_pages)
    
    context = {
        'bookings': bookings,
        'status_filter': status_filter,
        'payment_method_filter': payment_method_filter,
        'search_query': search_query,
    }
    
    return render(request, 'instructors/statements.html', context)

@instructor_required
def view_invoice(request, booking_id):
    booking = get_object_or_404(
        Booking,
        booking_id=booking_id,
        session__instructor=request.user,
        payment_status='completed'
    )
    
    context = {
        'booking': booking,
    }
    
    return render(request, 'instructors/invoice.html', context)

@instructor_required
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
            return redirect('instructors:tickets')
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
    
    return render(request, 'instructors/tickets.html', context)

@instructor_required
def delete_ticket(request, ticket_id):
    ticket = get_object_or_404(SupportTicket, ticket_id=ticket_id, user=request.user)
    
    if request.method == 'POST':
        ticket.delete()
        messages.success(request, 'Ticket deleted successfully!')
    
    return redirect('instructors:tickets')

@instructor_required
def instructor_settings(request):
    instructor_profile, created = InstructorProfile.objects.get_or_create(user=request.user)
    subjects = Subject.objects.filter(is_active=True).order_by('name')
    
    if request.method == 'POST':
        user = request.user
        
        user.first_name = request.POST.get('first_name')
        user.last_name = request.POST.get('last_name')
        user.phone = request.POST.get('phone')
        user.gender = request.POST.get('gender') or None
        user.date_of_birth = request.POST.get('date_of_birth') or None
        user.location = request.POST.get('location')
        user.bio = request.POST.get('bio')
        
        if request.FILES.get('profile_photo'):
            user.profile_picture = request.FILES['profile_photo']
        
        user.save()
        
        instructor_profile.specialization = request.POST.get('specialization', '')
        instructor_profile.experience_years = request.POST.get('experience_years') or 0
        instructor_profile.languages = request.POST.get('languages', '')
        instructor_profile.certifications = request.POST.get('certifications', '')
        instructor_profile.availability = request.POST.get('availability', '')
        
        stripe_account_id = request.POST.get('stripe_account_id', '').strip()
        instructor_profile.stripe_account_id = stripe_account_id
        
        instructor_profile.save()
        
        user.education.all().delete()
        degrees = request.POST.getlist('education_degree[]')
        universities = request.POST.getlist('education_university[]')
        from_dates = request.POST.getlist('education_from[]')
        to_dates = request.POST.getlist('education_to[]')
        
        for i in range(len(degrees)):
            if degrees[i] and universities[i]:
                Education.objects.create(
                    user=user,
                    degree=degrees[i],
                    university=universities[i],
                    from_date=from_dates[i] if from_dates[i] else None,
                    to_date=to_dates[i] if to_dates[i] else None
                )
        
        user.experience.all().delete()
        companies = request.POST.getlist('experience_company[]')
        positions = request.POST.getlist('experience_position[]')
        exp_from_dates = request.POST.getlist('experience_from[]')
        exp_to_dates = request.POST.getlist('experience_to[]')
        
        for i in range(len(companies)):
            if companies[i] and positions[i]:
                Experience.objects.create(
                    user=user,
                    company=companies[i],
                    position=positions[i],
                    from_date=exp_from_dates[i] if exp_from_dates[i] else None,
                    to_date=exp_to_dates[i] if exp_to_dates[i] else None
                )
        
        messages.success(request, 'Profile updated successfully!')
        return redirect('instructors:settings')
    
    instructor_documents = InstructorDocument.objects.filter(instructor=request.user)
    
    context = {
        'active_tab': 'profile',
        'instructor_profile': instructor_profile,
        'subjects': subjects,
        'instructor_documents': instructor_documents,
    }
    return render(request, 'instructors/settings.html', context)


@instructor_required
def settings_availability(request):
    days_of_week = Availability.DAYS_OF_WEEK
    availabilities = Availability.objects.filter(instructor=request.user).order_by('day_of_week', 'start_time')
    
    active_days = list(availabilities.values_list('day_of_week', flat=True).distinct())
    
    if request.method == 'POST':
        Availability.objects.filter(instructor=request.user).delete()
        
        for day_num, day_name in days_of_week:
            start_times = request.POST.getlist(f'start_time_{day_num}[]')
            end_times = request.POST.getlist(f'end_time_{day_num}[]')
            
            for start_time, end_time in zip(start_times, end_times):
                if start_time and end_time:
                    try:
                        Availability.objects.create(
                            instructor=request.user,
                            day_of_week=day_num,
                            start_time=start_time,
                            end_time=end_time,
                            is_available=True
                        )
                    except Exception as e:
                        messages.error(request, f'Error saving availability for {day_name}: {str(e)}')
                        return redirect('instructors:settings_availability')
        
        messages.success(request, 'Availability updated successfully!')
        return redirect('instructors:settings_availability')
    
    context = {
        'active_tab': 'availability',
        'days_of_week': days_of_week,
        'availabilities': availabilities,
        'active_days': active_days,
    }
    return render(request, 'instructors/settings.html', context)


@instructor_required
def settings_security(request):
    if request.method == 'POST':
        user = request.user
        current_password = request.POST.get('current_password')
        new_password = request.POST.get('new_password')
        confirm_password = request.POST.get('confirm_password')
        
        if not user.check_password(current_password):
            messages.error(request, 'Current password is incorrect.')
            return redirect('instructors:settings_security')
        
        if new_password != confirm_password:
            messages.error(request, 'New passwords do not match.')
            return redirect('instructors:settings_security')
        
        if len(new_password) < 8:
            messages.error(request, 'Password must be at least 8 characters long.')
            return redirect('instructors:settings_security')
        
        user.set_password(new_password)
        user.save()
        update_session_auth_hash(request, user)
        
        messages.success(request, 'Password changed successfully!')
        return redirect('instructors:settings_security')
    
    context = {
        'active_tab': 'security'
    }
    return render(request, 'instructors/settings.html', context)


@require_POST
@instructor_required
def delete_profile_photo(request):
    try:
        user = request.user
        if user.profile_picture:
            user.profile_picture.delete()
            user.save()
        return JsonResponse({'success': True})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)})


@require_POST
@instructor_required
def upload_document(request):
    try:
        document_type = request.POST.get('document_type')
        document_file = request.FILES.get('document_file')
        document_name = request.POST.get('document_name', '')
        
        if not document_type or not document_file:
            return JsonResponse({'success': False, 'error': 'Document type and file are required'})
        
        allowed_extensions = ['.pdf', '.jpg', '.jpeg', '.png', '.doc', '.docx']
        file_ext = os.path.splitext(document_file.name)[1].lower()
        if file_ext not in allowed_extensions:
            return JsonResponse({'success': False, 'error': 'Invalid file type. Allowed: PDF, JPG, PNG, DOC, DOCX'})
        
        if document_file.size > 10 * 1024 * 1024:
            return JsonResponse({'success': False, 'error': 'File size must be less than 10MB'})
        
        if not document_name:
            document_name = document_file.name
        
        document = InstructorDocument.objects.create(
            instructor=request.user,
            document_type=document_type,
            document_file=document_file,
            document_name=document_name,
            status='pending'
        )
        
        return JsonResponse({
            'success': True,
            'document': {
                'id': document.id,
                'name': document.document_name,
                'type': document.get_document_type_display(),
                'status': document.get_status_display(),
                'uploaded_at': document.uploaded_at.strftime('%d %b %Y'),
            }
        })
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)})


@require_POST
@instructor_required
def delete_document(request, document_id):
    try:
        document = get_object_or_404(InstructorDocument, id=document_id, instructor=request.user)
        
        if document.status == 'approved':
            return JsonResponse({'success': False, 'error': 'Cannot delete approved documents'})
        
        if document.document_file:
            document.document_file.delete()
        document.delete()
        
        return JsonResponse({'success': True})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)})


@instructor_required
def bookings(request):
    user = request.user
    
    status_filter = request.GET.get('status', 'all')
    search_query = request.GET.get('search', '')
    
    all_bookings = Booking.objects.filter(
        session__instructor=user
    ).select_related('session', 'session__subject', 'student')
    
    bookings = all_bookings.order_by('-scheduled_date', '-scheduled_time')
    
    date_filter = request.GET.get('date') or ''
    if date_filter:
        bookings = bookings.filter(scheduled_date=date_filter)

    if status_filter == 'upcoming':
        today = timezone.now().date()
        bookings = bookings.filter(
            scheduled_date__gte=today,
            status='confirmed'
        )
    elif status_filter != 'all':
        bookings = bookings.filter(status=status_filter)
    
    if search_query:
        bookings = bookings.filter(
            Q(booking_id__icontains=search_query) |
            Q(student__first_name__icontains=search_query) |
            Q(student__last_name__icontains=search_query) |
            Q(student__email__icontains=search_query) |
            Q(session__title__icontains=search_query)
        )
    
    today = timezone.now().date()
    stats = {
        'total': all_bookings.count(),
        'pending': all_bookings.filter(status='pending').count(),
        'confirmed': all_bookings.filter(status='confirmed').count(),
        'completed': all_bookings.filter(status='completed').count(),
        'cancelled': all_bookings.filter(status='cancelled').count(),
        'upcoming': all_bookings.filter(
            scheduled_date__gte=today,
            status='confirmed'
        ).count(),
    }
    
    paginator = Paginator(bookings, 10)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    
    context = {
        'bookings': page_obj,
        'stats': stats,
        'status_filter': status_filter,
        'search_query': search_query,
    }
    
    return render(request, 'instructors/bookings.html', context)


@instructor_required
def booking_detail(request, booking_id):
    booking = get_object_or_404(
        Booking.objects.select_related('session', 'session__subject', 'student', 'coupon', 'cancelled_by'),
        booking_id=booking_id,
        session__instructor=request.user
    )
    
    context = {
        'booking': booking,
    }
    
    return render(request, 'instructors/booking_detail.html', context)


@instructor_required
@require_POST
def mark_booking_completed(request, booking_id):
    booking = get_object_or_404(
        Booking,
        booking_id=booking_id,
        session__instructor=request.user
    )
    
    if booking.status != 'confirmed':
        messages.error(request, 'Only confirmed bookings can be marked as completed.')
        return redirect('instructors:booking_detail', booking_id=booking_id)
    
    booking.status = 'completed'
    booking.save()
    
    messages.success(request, f'Booking {booking.booking_id} marked as completed successfully!')
    return redirect('instructors:booking_detail', booking_id=booking_id)


@instructor_required
@require_POST
def cancel_booking(request, booking_id):
    booking = get_object_or_404(
        Booking,
        booking_id=booking_id,
        session__instructor=request.user
    )
    
    reason = request.POST.get('cancellation_reason', '')
    
    can_cancel, message = booking.can_cancel()
    if not can_cancel:
        messages.error(request, message)
        return redirect('instructors:booking_detail', booking_id=booking_id)
    
    success, msg = booking.cancel(cancelled_by=request.user, reason=reason)
    
    if success:
        messages.success(request, msg)
    else:
        messages.error(request, msg)
    
    return redirect('instructors:booking_detail', booking_id=booking_id)


@instructor_required
@require_POST
def update_meeting_link(request, booking_id):
    booking = get_object_or_404(
        Booking,
        booking_id=booking_id,
        session__instructor=request.user
    )
    
    meeting_link = request.POST.get('meeting_link', '').strip()
    meeting_password = request.POST.get('meeting_password', '').strip()
    
    if not meeting_link:
        messages.error(request, 'Meeting link is required.')
        return redirect('instructors:booking_detail', booking_id=booking_id)
    
    is_update = bool(booking.meeting_link)
    
    booking.meeting_link = meeting_link
    booking.meeting_password = meeting_password
    booking.save()
    
    try:
        recipients = [booking.student.email]
        
        primary_student_name = booking.student.get_full_name
        
        if booking.additional_students_info and 'students' in booking.additional_students_info:
            for student in booking.additional_students_info['students']:
                if student.get('email'):
                    recipients.append(student['email'])
        
        recipients = list(set(filter(None, recipients)))
        
        if not recipients:
            messages.warning(request, 'Meeting details updated, but no student email found.')
            return redirect('instructors:booking_detail', booking_id=booking_id)
        
        _start, _end = booking_window(booking)
        when_label = '%s, %s - %s' % (
            _start.strftime('%a %d %b %Y'),
            _start.strftime('%I:%M %p').lstrip('0'),
            _end.strftime('%I:%M %p').lstrip('0'),
        )

        context = {
            'booking': booking,
            'student_name': primary_student_name,
            'instructor': request.user,
            'session': booking.session,
            'meeting_link': meeting_link,
            'meeting_password': meeting_password,
            'is_update': is_update,
            'booking_url': request.build_absolute_uri(
                reverse('students:booking_detail', args=[booking.booking_id])
            ),
            'current_year': timezone.now().year,
            'when_label': when_label,
        }

        html_content = render_to_string('emails/meeting_link_notification.html', context)
        # A dedicated text part: the HTML is table-based now, so strip_tags
        # would hand the recipient a column of stray words.
        text_content = render_to_string('emails/meeting_link_notification.txt', context)
        
        subject = f'{"Updated " if is_update else ""}Meeting Link for Your Session - {booking.booking_id} | Levchary'
        from_email = settings.EMAIL_HOST_USER
        
        email_message = EmailMultiAlternatives(
            subject=subject,
            body=text_content,
            from_email=from_email,
            to=recipients,
            reply_to=[request.user.email, from_email]
        )
        
        email_message.attach_alternative(html_content, "text/html")
        email_message.send(fail_silently=False)
        
        logger.info(f"Meeting link email sent successfully for booking {booking.booking_id} to {len(recipients)} recipient(s)")
        
        messages.success(request, f'Meeting details updated and sent to {len(recipients)} student(s) successfully!')
        
    except Exception as e:
        logger.error(f"Failed to send meeting link email for booking {booking.booking_id}: {str(e)}")
        messages.warning(request, 'Meeting details updated, but failed to send email notification. Please share the link manually.')
    
    return redirect('instructors:booking_detail', booking_id=booking_id)

@instructor_required
def reviews(request):
    user = request.user
    
    reviews_list = Review.objects.filter(
        instructor=user,
        is_approved=True
    ).select_related('student', 'booking').order_by('-created_at')
    
    avg_rating = reviews_list.aggregate(avg=Avg('rating'))['avg'] or 0
    total_reviews = reviews_list.count()
    
    rating_distribution = {
        5: reviews_list.filter(rating=5).count(),
        4: reviews_list.filter(rating=4).count(),
        3: reviews_list.filter(rating=3).count(),
        2: reviews_list.filter(rating=2).count(),
        1: reviews_list.filter(rating=1).count(),
    }
    
    paginator = Paginator(reviews_list, 10)
    page = request.GET.get('page')
    
    try:
        reviews = paginator.page(page)
    except PageNotAnInteger:
        reviews = paginator.page(1)
    except EmptyPage:
        reviews = paginator.page(paginator.num_pages)
    
    context = {
        'reviews': reviews,
        'avg_rating': round(avg_rating, 2),
        'total_reviews': total_reviews,
        'rating_distribution': rating_distribution,
    }
    
    return render(request, 'instructors/reviews.html', context)

@instructor_required
def announcements_list(request):
    now = timezone.now()
    current_filter = request.GET.get('filter', 'all')
    
    announcements = Announcement.objects.filter(
        target_audience__in=['all', 'instructors'],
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
            target_audience__in=['all', 'instructors'],
            is_active=True,
            expires_at__gt=now
        ).count(),
        'unread': Announcement.objects.filter(
            target_audience__in=['all', 'instructors'],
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
    
    return render(request, 'instructors/announcements.html', context)


@instructor_required
def mark_announcement_read(request, announcement_id):
    if request.method == 'POST':
        announcement = get_object_or_404(Announcement, id=announcement_id)
        AnnouncementRead.objects.get_or_create(
            announcement=announcement,
            user=request.user
        )
        return JsonResponse({'success': True})
    
    return JsonResponse({'success': False})
