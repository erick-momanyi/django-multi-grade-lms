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
    Session, Booking, InstructorProfile, Announcement, Assignment, 
    GradeScale, GradeLevel, AssignmentSubmission, Quiz, QuizQuestion, 
    QuizChoice, QuizAttempt, PayoutRequest, Education, Experience, 
    PlatformSettings, Availability
)
from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger
from apps.users.models import Account as User
from apps.users.models import SupportTicket
import json
from django.views.decorators.http import require_POST
from django.contrib.auth import update_session_auth_hash
from django.urls import reverse
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils.html import strip_tags
from django.conf import settings
import logging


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
        'instructor_earnings': instructor_profile.get_instructor_earnings(),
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
    
    context = {
        'stats': stats,
        'recent_sessions': recent_sessions,
        'chart_data': json.dumps(chart_data),
        'start_date': start_date.strftime('%d/%m/%Y'),
        'end_date': end_date.strftime('%d/%m/%Y'),
        'current_year': current_year,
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
            'total_earnings': instructor_profile.get_instructor_earnings(),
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
        'draft': all_sessions.filter(status='draft').count(),
        'inactive': all_sessions.filter(status='inactive').count(),
        'total': all_sessions.count(),
    }
    
    if current_status in ['active', 'pending', 'draft', 'inactive']:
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
            subject = request.POST.get('subject')
            description = request.POST.get('description')
            duration = request.POST.get('duration')
            base_price = request.POST.get('base_price')
            group_discount_per_student = request.POST.get('group_discount_per_student', 0)
            max_group_discount = request.POST.get('max_group_discount', 0)
            status = request.POST.get('status', 'active')
            cover_image = request.FILES.get('cover_image')
            
            if not all([subject, description, duration, base_price]):
                messages.error(request, 'Please fill in all required fields.')
                return redirect('instructors:add_session')
            
            session = Session.objects.create(
                instructor=request.user,
                subject=subject,
                description=description,
                duration=int(duration),
                base_price=Decimal(base_price),
                group_discount_per_student=Decimal(group_discount_per_student) if group_discount_per_student else Decimal('0.00'),
                max_group_discount=Decimal(max_group_discount) if max_group_discount else Decimal('0.00'),
                status=status
            )
            
            if cover_image:
                session.cover_image = cover_image
                session.save()
            
            messages.success(request, 'Session created successfully!')
            return redirect('instructors:sessions')
            
        except ValueError as e:
            messages.error(request, f'Invalid input: {str(e)}')
            return redirect('instructors:add_session')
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
            session.subject = request.POST.get('subject')
            session.description = request.POST.get('description')
            session.duration = int(request.POST.get('duration'))
            session.base_price = Decimal(request.POST.get('base_price'))
            session.group_discount_per_student = Decimal(request.POST.get('group_discount_per_student', 0))
            session.max_group_discount = Decimal(request.POST.get('max_group_discount', 0))
            session.status = request.POST.get('status', 'active')
            
            remove_image = request.POST.get('remove_image') == 'true'
            if remove_image and session.cover_image:
                session.cover_image.delete(save=False)
                session.cover_image = None
            
            cover_image = request.FILES.get('cover_image')
            if cover_image:
                if session.cover_image:
                    session.cover_image.delete(save=False)
                session.cover_image = cover_image
            
            session.save()
            
            messages.success(request, 'Session updated successfully!')
            return redirect('instructors:sessions')
            
        except ValueError as e:
            messages.error(request, f'Invalid input: {str(e)}')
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
            messages.error(request, 'Cannot delete session with active bookings. Please archive it instead.')
            return redirect('instructors:sessions')
        
        if session.cover_image:
            session.cover_image.delete(save=False)
        
        session.delete()
        messages.success(request, 'Session deleted successfully!')
    
    return redirect('instructors:sessions')

@instructor_required
def announcements(request):
    user = request.user
    current_status = request.GET.get('status', 'all')
    search_query = request.GET.get('search', '')
    
    all_announcements = Announcement.objects.filter(instructor=user)
    
    stats = {
        'total': all_announcements.count(),
        'published': all_announcements.filter(status='published').count(),
        'draft': all_announcements.filter(status='draft').count(),
    }
    
    if current_status in ['published', 'draft']:
        announcements_list = all_announcements.filter(status=current_status)
    else:
        announcements_list = all_announcements
    
    if search_query:
        announcements_list = announcements_list.filter(
            Q(title__icontains=search_query) | 
            Q(description__icontains=search_query)
        )
    
    announcements_list = announcements_list.select_related('session')
    
    sessions = Session.objects.filter(instructor=user, status='active')
    
    context = {
        'announcements': announcements_list,
        'sessions': sessions,
        'stats': stats,
        'current_status': current_status,
        'search_query': search_query,
    }
    
    return render(request, 'instructors/announcements.html', context)

@instructor_required
def add_announcement(request):
    if request.method == 'POST':
        title = request.POST.get('title')
        description = request.POST.get('description', '')
        session_id = request.POST.get('session')
        status = request.POST.get('status', 'draft')
        
        announcement = Announcement.objects.create(
            instructor=request.user,
            title=title,
            description=description,
            status=status
        )
        
        if session_id:
            try:
                session = Session.objects.get(id=session_id, instructor=request.user)
                announcement.session = session
                announcement.save()
            except Session.DoesNotExist:
                pass
        
        messages.success(request, 'Announcement created successfully!')
        return redirect('instructors:announcements')
    
    return redirect('instructors:announcements')

@instructor_required
def edit_announcement(request, announcement_id):
    announcement = get_object_or_404(Announcement, id=announcement_id, instructor=request.user)
    
    if request.method == 'POST':
        announcement.title = request.POST.get('title')
        announcement.description = request.POST.get('description', '')
        announcement.status = request.POST.get('status', 'draft')
        
        session_id = request.POST.get('session')
        if session_id:
            try:
                session = Session.objects.get(id=session_id, instructor=request.user)
                announcement.session = session
            except Session.DoesNotExist:
                announcement.session = None
        else:
            announcement.session = None
        
        announcement.save()
        messages.success(request, 'Announcement updated successfully!')
        return redirect('instructors:announcements')
    
    return redirect('instructors:announcements')

@instructor_required
def delete_announcement(request, announcement_id):
    announcement = get_object_or_404(Announcement, id=announcement_id, instructor=request.user)
    
    if request.method == 'POST':
        announcement.delete()
        messages.success(request, 'Announcement deleted successfully!')
    
    return redirect('instructors:announcements')

@instructor_required
def assignments(request):
    user = request.user
    current_status = request.GET.get('status', 'all')
    search_query = request.GET.get('search', '')
    
    all_assignments = Assignment.objects.filter(instructor=user)
    
    stats = {
        'total': all_assignments.count(),
        'published': all_assignments.filter(status='published').count(),
        'draft': all_assignments.filter(status='draft').count(),
    }
    
    if current_status in ['published', 'draft']:
        assignments_list = all_assignments.filter(status=current_status)
    else:
        assignments_list = all_assignments
    
    if search_query:
        assignments_list = assignments_list.filter(
            Q(title__icontains=search_query) | 
            Q(description__icontains=search_query) |
            Q(instructions__icontains=search_query)
        )
    
    assignments_list = assignments_list.select_related('session', 'grade_scale')
    sessions = Session.objects.filter(instructor=user, status='active')
    grade_scales = GradeScale.objects.filter(instructor=user)
    
    context = {
        'assignments': assignments_list,
        'sessions': sessions,
        'grade_scales': grade_scales,
        'stats': stats,
        'current_status': current_status,
        'search_query': search_query,
    }
    
    return render(request, 'instructors/assignments.html', context)

@instructor_required
def add_assignment(request):
    if request.method == 'POST':
        title = request.POST.get('title')
        description = request.POST.get('description', '')
        instructions = request.POST.get('instructions')
        total_marks = request.POST.get('total_marks', 100)
        due_date = request.POST.get('due_date')
        session_id = request.POST.get('session')
        grade_scale_id = request.POST.get('grade_scale')
        status = request.POST.get('status', 'draft')
        attachment = request.FILES.get('attachment')
        
        assignment = Assignment.objects.create(
            instructor=request.user,
            title=title,
            description=description,
            instructions=instructions,
            total_marks=total_marks,
            due_date=due_date,
            status=status,
            attachment=attachment
        )
        
        if session_id:
            try:
                session = Session.objects.get(id=session_id, instructor=request.user)
                assignment.session = session
            except Session.DoesNotExist:
                pass
        
        if grade_scale_id:
            try:
                grade_scale = GradeScale.objects.get(id=grade_scale_id, instructor=request.user)
                assignment.grade_scale = grade_scale
            except GradeScale.DoesNotExist:
                pass
        
        assignment.save()
        messages.success(request, 'Assignment created successfully!')
        return redirect('instructors:assignments')
    
    return redirect('instructors:assignments')

@instructor_required
def edit_assignment(request, assignment_id):
    assignment = get_object_or_404(Assignment, id=assignment_id, instructor=request.user)
    
    if request.method == 'POST':
        assignment.title = request.POST.get('title')
        assignment.description = request.POST.get('description', '')
        assignment.instructions = request.POST.get('instructions')
        assignment.total_marks = request.POST.get('total_marks', 100)
        assignment.due_date = request.POST.get('due_date')
        assignment.status = request.POST.get('status', 'draft')
        
        if 'attachment' in request.FILES:
            assignment.attachment = request.FILES['attachment']
        
        session_id = request.POST.get('session')
        if session_id:
            try:
                session = Session.objects.get(id=session_id, instructor=request.user)
                assignment.session = session
            except Session.DoesNotExist:
                assignment.session = None
        else:
            assignment.session = None
        
        grade_scale_id = request.POST.get('grade_scale')
        if grade_scale_id:
            try:
                grade_scale = GradeScale.objects.get(id=grade_scale_id, instructor=request.user)
                assignment.grade_scale = grade_scale
            except GradeScale.DoesNotExist:
                assignment.grade_scale = None
        else:
            assignment.grade_scale = None
        
        assignment.save()
        messages.success(request, 'Assignment updated successfully!')
        return redirect('instructors:assignments')
    
    return redirect('instructors:assignments')

@instructor_required
def delete_assignment(request, assignment_id):
    assignment = get_object_or_404(Assignment, id=assignment_id, instructor=request.user)
    
    if request.method == 'POST':
        assignment.delete()
        messages.success(request, 'Assignment deleted successfully!')
    
    return redirect('instructors:assignments')

@instructor_required
def grade_scales(request):
    user = request.user
    scales = GradeScale.objects.filter(instructor=user).prefetch_related('grade_levels')
    
    context = {
        'scales': scales,
    }
    
    return render(request, 'instructors/grade_scales.html', context)

@instructor_required
def add_grade_scale(request):
    if request.method == 'POST':
        name = request.POST.get('name')
        is_default = request.POST.get('is_default') == 'on'
        
        scale = GradeScale.objects.create(
            instructor=request.user,
            name=name,
            is_default=is_default
        )
        
        messages.success(request, 'Grade scale created successfully!')
        return redirect('instructors:grade_scales')
    
    return redirect('instructors:grade_scales')

@instructor_required
def edit_grade_scale(request, scale_id):
    scale = get_object_or_404(GradeScale, id=scale_id, instructor=request.user)
    
    if request.method == 'POST':
        scale.name = request.POST.get('name')
        scale.is_default = request.POST.get('is_default') == 'on'
        scale.save()
        
        messages.success(request, 'Grade scale updated successfully!')
        return redirect('instructors:grade_scales')
    
    return redirect('instructors:grade_scales')

@instructor_required
def delete_grade_scale(request, scale_id):
    scale = get_object_or_404(GradeScale, id=scale_id, instructor=request.user)
    
    if request.method == 'POST':
        scale.delete()
        messages.success(request, 'Grade scale deleted successfully!')
    
    return redirect('instructors:grade_scales')

@instructor_required
def add_grade_level(request, scale_id):
    scale = get_object_or_404(GradeScale, id=scale_id, instructor=request.user)
    
    if request.method == 'POST':
        letter = request.POST.get('letter')
        min_percentage = request.POST.get('min_percentage')
        max_percentage = request.POST.get('max_percentage')
        gpa_value = request.POST.get('gpa_value')
        color = request.POST.get('color', '#4CAF50')
        description = request.POST.get('description', '')
        
        try:
            GradeLevel.objects.create(
                grade_scale=scale,
                letter=letter,
                min_percentage=min_percentage,
                max_percentage=max_percentage,
                gpa_value=gpa_value if gpa_value else None,
                color=color,
                description=description
            )
            messages.success(request, 'Grade level added successfully!')
        except Exception as e:
            messages.error(request, f'Error adding grade level: {str(e)}')
    
    return redirect('instructors:grade_scales')

@instructor_required
def edit_grade_level(request, level_id):
    level = get_object_or_404(GradeLevel, id=level_id, grade_scale__instructor=request.user)
    
    if request.method == 'POST':
        level.letter = request.POST.get('letter')
        level.min_percentage = request.POST.get('min_percentage')
        level.max_percentage = request.POST.get('max_percentage')
        level.gpa_value = request.POST.get('gpa_value') if request.POST.get('gpa_value') else None
        level.color = request.POST.get('color', '#4CAF50')
        level.description = request.POST.get('description', '')
        
        try:
            level.save()
            messages.success(request, 'Grade level updated successfully!')
        except Exception as e:
            messages.error(request, f'Error updating grade level: {str(e)}')
    
    return redirect('instructors:grade_scales')

@instructor_required
def delete_grade_level(request, level_id):
    level = get_object_or_404(GradeLevel, id=level_id, grade_scale__instructor=request.user)
    
    if request.method == 'POST':
        level.delete()
        messages.success(request, 'Grade level deleted successfully!')
    
    return redirect('instructors:grade_scales')

@instructor_required
def students(request):
    user = request.user
    search_query = request.GET.get('search', '')
    
    students_list = User.objects.filter(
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
    
    return render(request, 'instructors/students_list.html', context)

@instructor_required
def students_grid(request):
    user = request.user
    search_query = request.GET.get('search', '')
    
    students_list = User.objects.filter(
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
    
    return render(request, 'instructors/students_grid.html', context)

@instructor_required
def student_detail(request, student_id):
    user = request.user
    
    student = get_object_or_404(
        User,
        id=student_id,
        role='student',
    )
    
    bookings = Booking.objects.filter(
        student=student,
        session__instructor=user
    ).select_related('session').order_by('-scheduled_date')
    
    submissions = AssignmentSubmission.objects.filter(
        student=student,
        assignment__instructor=user
    ).select_related('assignment').order_by('-submitted_at')
    
    total_bookings = bookings.count()
    completed_bookings = bookings.filter(status='completed').count()
    total_spent = bookings.filter(
        payment_status='completed'
    ).aggregate(total=Sum('final_amount'))['total'] or 0
    
    context = {
        'student': student,
        'bookings': bookings,
        'submissions': submissions,
        'total_bookings': total_bookings,
        'completed_bookings': completed_bookings,
        'total_spent': total_spent,
    }
    
    return render(request, 'instructors/student_detail.html', context)

@instructor_required
def quiz(request):
    user = request.user
    search_query = request.GET.get('search', '')
    
    quizzes_list = Quiz.objects.filter(instructor=user).annotate(
        questions_count=Count('questions'),
        attempts_count=Count('attempts')
    )
    
    if search_query:
        quizzes_list = quizzes_list.filter(
            Q(title__icontains=search_query) |
            Q(description__icontains=search_query)
        )
    
    quizzes_list = quizzes_list.select_related('session').order_by('-created_at')
    
    sessions = Session.objects.filter(instructor=user, status='active')
    
    context = {
        'quizzes': quizzes_list,
        'sessions': sessions,
        'search_query': search_query,
    }
    
    return render(request, 'instructors/quiz.html', context)

@instructor_required
def add_quiz(request):
    if request.method == 'POST':
        title = request.POST.get('title')
        session_id = request.POST.get('session')
        duration_minutes = request.POST.get('duration_minutes')
        total_marks = request.POST.get('total_marks', 100)
        pass_marks = request.POST.get('pass_marks')
        status = request.POST.get('status', 'draft')
        
        quiz = Quiz.objects.create(
            instructor=request.user,
            title=title,
            duration_minutes=duration_minutes,
            total_marks=total_marks,
            pass_marks=pass_marks,
            status=status
        )
        
        if session_id:
            try:
                session = Session.objects.get(id=session_id, instructor=request.user)
                quiz.session = session
                quiz.save()
            except Session.DoesNotExist:
                pass
        
        messages.success(request, 'Quiz created successfully!')
        return redirect('instructors:quiz_questions', quiz_id=quiz.id)
    
    return redirect('instructors:quiz')

@instructor_required
def edit_quiz(request, quiz_id):
    quiz = get_object_or_404(Quiz, id=quiz_id, instructor=request.user)
    
    if request.method == 'POST':
        quiz.title = request.POST.get('title')
        quiz.duration_minutes = request.POST.get('duration_minutes')
        quiz.total_marks = request.POST.get('total_marks', 100)
        quiz.pass_marks = request.POST.get('pass_marks')
        quiz.status = request.POST.get('status', 'draft')
        
        session_id = request.POST.get('session')
        if session_id:
            try:
                session = Session.objects.get(id=session_id, instructor=request.user)
                quiz.session = session
            except Session.DoesNotExist:
                quiz.session = None
        else:
            quiz.session = None
        
        quiz.save()
        messages.success(request, 'Quiz updated successfully!')
        return redirect('instructors:quiz')
    
    return redirect('instructors:quiz')

@instructor_required
def delete_quiz(request, quiz_id):
    quiz = get_object_or_404(Quiz, id=quiz_id, instructor=request.user)
    
    if request.method == 'POST':
        quiz.delete()
        messages.success(request, 'Quiz deleted successfully!')
    
    return redirect('instructors:quiz')

@instructor_required
def quiz_questions(request, quiz_id):
    quiz = get_object_or_404(Quiz, id=quiz_id, instructor=request.user)
    questions = quiz.questions.prefetch_related('choices').all()
    
    context = {
        'quiz': quiz,
        'questions': questions,
    }
    
    return render(request, 'instructors/quiz_questions.html', context)

@instructor_required
def add_question(request, quiz_id):
    quiz = get_object_or_404(Quiz, id=quiz_id, instructor=request.user)
    
    if request.method == 'POST':
        question_text = request.POST.get('question_text')
        question_type = request.POST.get('question_type', 'multiple_choice')
        marks = request.POST.get('marks', 1)
        
        last_question = quiz.questions.order_by('-order').first()
        order = (last_question.order + 1) if last_question else 1
        
        question = QuizQuestion.objects.create(
            quiz=quiz,
            question_text=question_text,
            question_type=question_type,
            marks=marks,
            order=order
        )
        
        choice_texts = request.POST.getlist('choice_text[]')
        correct_answers = request.POST.getlist('is_correct[]')
        
        for i, choice_text in enumerate(choice_texts):
            if choice_text.strip():
                QuizChoice.objects.create(
                    question=question,
                    choice_text=choice_text,
                    is_correct=str(i) in correct_answers,
                    order=i + 1
                )
        
        messages.success(request, 'Question added successfully!')
        return redirect('instructors:quiz_questions', quiz_id=quiz.id)
    
    return redirect('instructors:quiz_questions', quiz_id=quiz.id)

@instructor_required
def edit_question(request, question_id):
    question = get_object_or_404(QuizQuestion, id=question_id, quiz__instructor=request.user)
    
    if request.method == 'POST':
        question.question_text = request.POST.get('question_text')
        question.question_type = request.POST.get('question_type', 'multiple_choice')
        question.marks = request.POST.get('marks', 1)
        question.save()
        
        question.choices.all().delete()
        
        choice_texts = request.POST.getlist('choice_text[]')
        correct_answers = request.POST.getlist('is_correct[]')
        
        for i, choice_text in enumerate(choice_texts):
            if choice_text.strip():
                QuizChoice.objects.create(
                    question=question,
                    choice_text=choice_text,
                    is_correct=str(i) in correct_answers,
                    order=i + 1
                )
        
        messages.success(request, 'Question updated successfully!')
        return redirect('instructors:quiz_questions', quiz_id=question.quiz.id)
    
    return redirect('instructors:quiz_questions', quiz_id=question.quiz.id)

@instructor_required
def delete_question(request, question_id):
    question = get_object_or_404(QuizQuestion, id=question_id, quiz__instructor=request.user)
    quiz_id = question.quiz.id
    
    if request.method == 'POST':
        question.delete()
        messages.success(request, 'Question deleted successfully!')
    
    return redirect('instructors:quiz_questions', quiz_id=quiz_id)

@instructor_required
def quiz_results(request):
    user = request.user
    
    quizzes = Quiz.objects.filter(instructor=user).annotate(
        total_attempts=Count('attempts', filter=Q(attempts__status='completed')),
        avg_score=Avg('attempts__percentage', filter=Q(attempts__status='completed'))
    ).order_by('-created_at')
    
    context = {
        'quizzes': quizzes,
    }
    
    return render(request, 'instructors/quiz_results.html', context)

@instructor_required
def quiz_results_detail(request, quiz_id):
    user = request.user
    quiz = get_object_or_404(Quiz, id=quiz_id, instructor=user)
    
    attempts_list = QuizAttempt.objects.filter(
        quiz=quiz,
        status='completed'
    ).select_related('student').order_by('-completed_at')
    
    total_participants = attempts_list.values('student').distinct().count()
    total_attempts = attempts_list.count()
    average_score = attempts_list.aggregate(avg=Avg('percentage'))['avg'] or 0
    average_time = attempts_list.aggregate(avg=Avg('time_taken_seconds'))['avg'] or 0
    
    stats = {
        'total_participants': total_participants,
        'total_attempts': total_attempts,
        'average_score': round(average_score, 2),
        'average_time': average_time,
    }
    
    paginator = Paginator(attempts_list, 10)
    page = request.GET.get('page')
    
    try:
        attempts = paginator.page(page)
    except PageNotAnInteger:
        attempts = paginator.page(1)
    except EmptyPage:
        attempts = paginator.page(paginator.num_pages)
    
    context = {
        'quiz': quiz,
        'attempts': attempts,
        'stats': stats,
    }
    
    return render(request, 'instructors/quiz_results_detail.html', context)

@instructor_required
def certificates(request):
    return HttpResponse("Certificates - Issue and manage student completion certificates")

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
        total_revenue = instructor_profile.get_instructor_earnings()
        platform_fee = instructor_profile.get_platform_fees()
        total_students = instructor_profile.get_total_students_taught()
        instructor_share_percentage = PlatformSettings.get_settings().instructor_share_percentage
        
        monthly_earnings_data = instructor_profile.get_monthly_earnings(year)
        monthly_data = []
        for item in monthly_earnings_data:
            monthly_data.append({
                'month': item['month'].strftime('%B'),
                'earnings': float(item['earnings'])
            })
    else:
        total_revenue = Decimal('0.00')
        platform_fee = Decimal('0.00')
        total_students = 0
        instructor_share_percentage = 0
        monthly_data = []
    
    all_bookings = Booking.objects.filter(
        session__instructor=user,
        payment_status='completed',
        status='completed'
    ).select_related('session', 'student').order_by('-scheduled_date')
    
    context = {
        'total_revenue': total_revenue,
        'platform_fee': platform_fee,
        'rating': instructor_profile.rating if instructor_profile else 0,
        'total_students': total_students,
        'instructor_share_percentage': instructor_share_percentage,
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
        total_earnings = instructor_profile.get_instructor_earnings()
    except InstructorProfile.DoesNotExist:
        available_balance = Decimal('0.00')
        total_earnings = Decimal('0.00')
    
    paid_out = PayoutRequest.objects.filter(
        instructor=user,
        status='completed'
    ).aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
    
    status_filter = request.GET.get('status')
    payment_method_filter = request.GET.get('payment_method')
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
        has_stripe_account = bool(instructor_profile.stripe_account_id)
    except InstructorProfile.DoesNotExist:
        has_stripe_account = False
    
    context = {
        'available_balance': available_balance,
        'total_earnings': total_earnings,
        'paid_out': paid_out,
        'payouts': payouts,
        'has_stripe_account': has_stripe_account,
        'status_filter': status_filter,
        'payment_method_filter': payment_method_filter,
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
    ).select_related('session', 'student', 'coupon')
    
    if status_filter:
        bookings_list = bookings_list.filter(status=status_filter)
    
    if payment_method_filter:
        bookings_list = bookings_list.filter(payment_method__icontains=payment_method_filter)
    
    if search_query:
        bookings_list = bookings_list.filter(
            Q(booking_id__icontains=search_query) |
            Q(session__subject__icontains=search_query) |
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
def messages_view(request):
    return HttpResponse("Messages - Inbox and messaging system with students")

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
    
    if request.method == 'POST':
        user = request.user
        
        # Update user fields
        user.first_name = request.POST.get('first_name')
        user.last_name = request.POST.get('last_name')
        user.email = request.POST.get('email')
        user.phone = request.POST.get('phone')
        user.gender = request.POST.get('gender') or None
        user.date_of_birth = request.POST.get('date_of_birth') or None
        user.location = request.POST.get('location')
        user.bio = request.POST.get('bio')
        
        if request.FILES.get('profile_photo'):
            user.profile_picture = request.FILES['profile_photo']
        
        user.save()
        
        # Update instructor profile fields
        instructor_profile.specialization = request.POST.get('specialization', '')
        instructor_profile.hourly_rate = request.POST.get('hourly_rate', 0)
        instructor_profile.experience_years = request.POST.get('experience_years', 0)
        instructor_profile.languages = request.POST.get('languages', '')
        instructor_profile.certifications = request.POST.get('certifications', '')
        instructor_profile.availability = request.POST.get('availability', '')
        
        # Update Stripe Account ID
        stripe_account_id = request.POST.get('stripe_account_id', '').strip()
        instructor_profile.stripe_account_id = stripe_account_id
        
        # Update subjects
        subjects_list = request.POST.getlist('subjects[]')
        instructor_profile.subjects = ', '.join(subjects_list) if subjects_list else ''
        
        instructor_profile.save()
        
        # Update education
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
        
        # Update experience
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
    
    context = {
        'active_tab': 'profile',
        'instructor_profile': instructor_profile
    }
    return render(request, 'instructors/settings.html', context)

@instructor_required
def settings_availability(request):
    days_of_week = Availability.DAYS_OF_WEEK
    availabilities = Availability.objects.filter(instructor=request.user).order_by('day_of_week', 'start_time')
    
    # Get active days
    active_days = list(availabilities.values_list('day_of_week', flat=True).distinct())
    
    if request.method == 'POST':
        # Delete all existing availability slots
        Availability.objects.filter(instructor=request.user).delete()
        
        # Process each day
        for day_num, day_name in days_of_week:
            start_times = request.POST.getlist(f'start_time_{day_num}[]')
            end_times = request.POST.getlist(f'end_time_{day_num}[]')
            
            # Create new availability slots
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

@instructor_required
def settings_notifications(request):
    if request.method == 'POST':
        user = request.user
        
        user.email_booking_notifications = 'email_booking_notifications' in request.POST
        user.email_payment_updates = 'email_payment_updates' in request.POST
        user.email_new_messages = 'email_new_messages' in request.POST
        user.email_promotions = 'email_promotions' in request.POST
        user.sms_booking_reminders = 'sms_booking_reminders' in request.POST
        user.sms_urgent_updates = 'sms_urgent_updates' in request.POST
        
        user.save()
        
        messages.success(request, 'Notification preferences updated successfully!')
        return redirect('instructors:settings_notifications')
    
    context = {
        'active_tab': 'notifications'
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

@require_POST
@instructor_required
def delete_account(request):
    reason = request.POST.get('reason')
    other_reason = request.POST.get('other_reason')
    
    user = request.user
    user.is_active = False
    user.deletion_reason = reason
    user.deletion_other_reason = other_reason
    user.save()
    
    messages.success(request, 'Your account has been deactivated.')
    return redirect('main:home')

@instructor_required
def availability(request):
    return HttpResponse("Availability - Set weekly schedule for student bookings")

@instructor_required
def bookings(request):
    user = request.user
    
    status_filter = request.GET.get('status', 'all')
    search_query = request.GET.get('search', '')
    
    all_bookings = Booking.objects.filter(
        session__instructor=user
    ).select_related('session', 'student')
    
    bookings = all_bookings.order_by('scheduled_date', 'scheduled_time')
    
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
            Q(session__subject__icontains=search_query)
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
        Booking,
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
    
    # Check if meeting link is being updated (not first time)
    is_update = bool(booking.meeting_link)
    
    booking.meeting_link = meeting_link
    booking.meeting_password = meeting_password
    booking.save()
    
    # Send meeting link to all students
    try:
        # Collect all student emails
        recipients = [booking.student_email]
        
        # Get primary student name
        primary_student_name = booking.get_student_full_name()
        
        # Add additional students if any
        if booking.additional_students_info and 'students' in booking.additional_students_info:
            for student in booking.additional_students_info['students']:
                if student.get('email'):
                    recipients.append(student['email'])
        
        # Remove duplicates
        recipients = list(set(filter(None, recipients)))
        
        if not recipients:
            messages.warning(request, 'Meeting details updated, but no student email found.')
            return redirect('instructors:booking_detail', booking_id=booking_id)
        
        # Prepare email context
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
        }
        
        # Render email templates
        html_content = render_to_string('emails/meeting_link_notification.html', context)
        text_content = strip_tags(html_content)
        
        # Email subject
        subject = f'{"Updated " if is_update else ""}Meeting Link for Your Session - {booking.booking_id} | Levchary'
        from_email = settings.EMAIL_HOST_USER
        
        # Create and send email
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
        print(f"Error sending meeting link email: {e}")
    
    return redirect('instructors:booking_detail', booking_id=booking_id)

@instructor_required
def booking_details(request, booking_id):
    return redirect('instructors:booking_detail', booking_id=booking_id)

@instructor_required
def reviews(request):
    return HttpResponse("Reviews - View all student reviews and ratings")

@instructor_required
def coupons(request):
    return HttpResponse("Coupons - Create and manage discount coupons for sessions")

@instructor_required
def create_coupon(request):
    return HttpResponse("Create Coupon - Form to create new discount coupon with validity dates")
