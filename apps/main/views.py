from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.db.models import Q, Count, Sum, Avg
from django.core.paginator import Paginator
from django.views.decorators.http import require_http_methods
from .models import ContactMessage, FAQ, NewsletterSubscriber, LegalContent
from apps.instructors.models import Session, InstructorProfile, Review, Booking, Availability, Education, Experience
from apps.users.models import Favorite
from apps.admins.models import Subject


def home(request):
    featured_instructors = InstructorProfile.objects.filter(
        user__is_active=True,
        is_approved=True
    ).select_related('user').order_by('-rating', '-total_sessions')[:6]
    
    popular_sessions = Session.objects.filter(
        status='active'
    ).select_related('instructor', 'subject').annotate(
        total_bookings=Count('bookings', filter=Q(bookings__status__in=['confirmed', 'completed']))
    ).order_by('-total_bookings')[:6]
    
    subjects = Subject.objects.filter(is_active=True).order_by('name')[:8]
    
    recent_reviews = Review.objects.filter(
        is_approved=True
    ).select_related('student', 'instructor').order_by('-created_at')[:6]
    
    stats = {
        'total_instructors': InstructorProfile.objects.filter(is_approved=True, user__is_active=True).count(),
        'total_sessions': Session.objects.filter(status='active').count(),
        'total_students': Booking.objects.filter(status__in=['confirmed', 'completed']).values('student').distinct().count(),
        'total_reviews': Review.objects.filter(is_approved=True).count(),
    }
    
    context = {
        'featured_instructors': featured_instructors,
        'popular_sessions': popular_sessions,
        'subjects': subjects,
        'recent_reviews': recent_reviews,
        'stats': stats,
    }
    
    return render(request, 'main/home.html', context)


def about(request):
    stats = {
        'total_instructors': InstructorProfile.objects.filter(is_approved=True, user__is_active=True).count(),
        'total_sessions': Session.objects.filter(status='active').count(),
        'total_students': Booking.objects.filter(status__in=['confirmed', 'completed']).values('student').distinct().count(),
        'total_bookings': Booking.objects.filter(status__in=['confirmed', 'completed']).count(),
    }
    
    context = {
        'stats': stats,
    }
    
    return render(request, 'main/about.html', context)


@require_http_methods(["GET", "POST"])
def contact(request):
    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        email = request.POST.get('email', '').strip()
        phone = request.POST.get('phone', '').strip()
        subject = request.POST.get('subject', '').strip()
        message = request.POST.get('message', '').strip()
        
        if not name or not email or not message:
            messages.error(request, 'Please fill in all required fields.')
            return redirect('main:contact')
        
        try:
            full_message = f"Subject: {subject}\n\n{message}" if subject else message
            ContactMessage.objects.create(
                name=name,
                email=email,
                phone=phone,
                message=full_message
            )
            messages.success(request, 'Thank you for contacting us! We will get back to you soon.')
            return redirect('main:contact')
        except Exception as e:
            messages.error(request, 'An error occurred. Please try again later.')
            return redirect('main:contact')
    
    return render(request, 'main/contact.html')


def faq(request):
    faqs = FAQ.objects.filter(is_active=True).order_by('order', 'id')
    
    context = {
        'faqs': faqs,
    }
    
    return render(request, 'main/faq.html', context)


def terms(request):
    try:
        terms_content = LegalContent.objects.get(page_type='terms', is_active=True)
    except LegalContent.DoesNotExist:
        terms_content = None
    
    context = {
        'content': terms_content,
    }
    
    return render(request, 'main/terms.html', context)


def privacy(request):
    try:
        privacy_content = LegalContent.objects.get(page_type='privacy', is_active=True)
    except LegalContent.DoesNotExist:
        privacy_content = None
    
    context = {
        'content': privacy_content,
    }
    
    return render(request, 'main/privacy.html', context)


def instructors(request):
    instructors_list = InstructorProfile.objects.filter(
        user__is_active=True,
        is_approved=True
    ).select_related('user').annotate(
        sessions_count=Count('user__instructor_sessions', filter=Q(user__instructor_sessions__status='active')),
        students_count=Count('user__instructor_sessions__bookings__student', distinct=True, filter=Q(user__instructor_sessions__bookings__status__in=['confirmed', 'completed']))
    )
    
    search_query = request.GET.get('search', '').strip()
    if search_query:
        instructors_list = instructors_list.filter(
            Q(user__first_name__icontains=search_query) |
            Q(user__last_name__icontains=search_query) |
            Q(specialization__icontains=search_query) |
            Q(bio__icontains=search_query)
        )
    
    experience = request.GET.get('experience', '')
    if experience == '5+':
        instructors_list = instructors_list.filter(experience_years__gte=5)
    elif experience == '3-5':
        instructors_list = instructors_list.filter(experience_years__gte=3, experience_years__lt=5)
    elif experience == '1-3':
        instructors_list = instructors_list.filter(experience_years__gte=1, experience_years__lt=3)
    elif experience == '0-1':
        instructors_list = instructors_list.filter(experience_years__lt=1)
    
    min_rating = request.GET.get('min_rating', '')
    if min_rating:
        try:
            min_rating_float = float(min_rating)
            instructors_list = instructors_list.filter(rating__gte=min_rating_float)
        except ValueError:
            pass
    
    available_now = request.GET.get('available_now', '')
    if available_now:
        instructors_list = instructors_list.filter(
            user__instructor_sessions__status='active'
        ).distinct()
    
    sort_by = request.GET.get('sort', 'popular')
    if sort_by == 'rating':
        instructors_list = instructors_list.order_by('-rating', '-total_reviews')
    elif sort_by == 'reviews':
        instructors_list = instructors_list.order_by('-total_reviews', '-rating')
    elif sort_by == 'students':
        instructors_list = instructors_list.order_by('-students_count', '-rating')
    elif sort_by == 'experience':
        instructors_list = instructors_list.order_by('-experience_years', '-rating')
    elif sort_by == 'name':
        instructors_list = instructors_list.order_by('user__first_name', 'user__last_name')
    else:
        instructors_list = instructors_list.order_by('-students_count', '-rating', '-total_reviews')
    
    paginator = Paginator(instructors_list, 12)
    page_number = request.GET.get('page', 1)
    instructors_page = paginator.get_page(page_number)
    
    for instructor in instructors_page:
        instructor.languages_list = instructor.get_languages_list()
    
    context = {
        'instructors': instructors_page,
        'total_count': paginator.count,
        'search_query': search_query,
        'experience': experience,
        'min_rating': min_rating,
        'available_now': available_now,
        'sort_by': sort_by,
    }
    
    return render(request, 'main/instructors.html', context)


def instructor_detail(request, instructor_id):
    instructor = get_object_or_404(
        InstructorProfile.objects.select_related('user'),
        user__id=instructor_id,
        user__is_active=True,
        is_approved=True
    )
    
    sessions = Session.objects.filter(
        instructor=instructor.user,
        status='active'
    ).select_related('subject').order_by('-created_at')
    
    education_list = Education.objects.filter(user=instructor.user).order_by('-to_date', '-from_date')
    
    experience_list = Experience.objects.filter(user=instructor.user).order_by('-to_date', '-from_date')
    
    reviews = Review.objects.filter(
        instructor=instructor.user,
        is_approved=True
    ).select_related('student', 'booking').order_by('-created_at')
    
    reviews_paginator = Paginator(reviews, 10)
    reviews_page_number = request.GET.get('reviews_page', 1)
    reviews_page = reviews_paginator.get_page(reviews_page_number)
    
    total_sessions = sessions.count()
    total_students = instructor.get_unique_students_count()
    total_bookings = instructor.get_completed_bookings_count()
    
    languages = instructor.get_languages_list()
    certifications = [c.strip() for c in instructor.certifications.split(',')] if instructor.certifications else []
    
    is_favorite = False
    if request.user.is_authenticated and request.user.role == 'student':
        is_favorite = Favorite.objects.filter(
            student=request.user,
            instructor=instructor.user
        ).exists()
    
    availability_slots = Availability.objects.filter(
        instructor=instructor.user,
        is_available=True
    ).order_by('day_of_week', 'start_time')
    
    context = {
        'instructor': instructor,
        'sessions': sessions,
        'education_list': education_list,
        'experience_list': experience_list,
        'reviews': reviews_page,
        'total_sessions': total_sessions,
        'total_students': total_students,
        'total_bookings': total_bookings,
        'languages': languages,
        'certifications': certifications,
        'is_favorite': is_favorite,
        'availability_slots': availability_slots,
    }
    
    return render(request, 'main/instructor_detail.html', context)


def sessions_list(request):
    sessions = Session.objects.filter(
        status='active'
    ).select_related('instructor', 'instructor__instructor_profile', 'subject').order_by('-created_at')
    
    search_query = request.GET.get('search', '').strip()
    if search_query:
        sessions = sessions.filter(
            Q(title__icontains=search_query) |
            Q(description__icontains=search_query) |
            Q(instructor__first_name__icontains=search_query) |
            Q(instructor__last_name__icontains=search_query) |
            Q(subject__name__icontains=search_query)
        )
    
    selected_subjects = request.GET.getlist('subjects')
    if selected_subjects:
        sessions = sessions.filter(subject__id__in=selected_subjects)
    
    selected_instructors = request.GET.getlist('instructors')
    if selected_instructors:
        sessions = sessions.filter(instructor_id__in=selected_instructors)
    
    session_type = request.GET.get('session_type', '')
    if session_type in ['online', 'in_person']:
        sessions = sessions.filter(available_session_types__icontains=session_type)
    
    min_rating = request.GET.get('min_rating', '')
    if min_rating:
        try:
            min_rating_float = float(min_rating)
            sessions = sessions.filter(instructor__instructor_profile__rating__gte=min_rating_float)
        except ValueError:
            pass
    
    has_group_discount = request.GET.get('has_group_discount', '')
    if has_group_discount:
        sessions = sessions.filter(subject__group_discount_per_student__gt=0)
    
    sort_by = request.GET.get('sort', 'newest')
    if sort_by == 'newest':
        sessions = sessions.order_by('-created_at')
    elif sort_by == 'popular':
        sessions = sessions.annotate(
            total_bookings=Count('bookings', filter=Q(bookings__status__in=['confirmed', 'completed']))
        ).order_by('-total_bookings', '-created_at')
    elif sort_by == 'rating':
        sessions = sessions.order_by('-instructor__instructor_profile__rating', '-created_at')
    elif sort_by == 'title':
        sessions = sessions.order_by('title')
    
    available_subjects = Subject.objects.filter(is_active=True).order_by('name')
    
    available_instructors = InstructorProfile.objects.filter(
        is_approved=True,
        user__instructor_sessions__status='active'
    ).distinct().select_related('user').order_by('user__first_name', 'user__last_name')
    
    paginator = Paginator(sessions, 12)
    page_number = request.GET.get('page', 1)
    page_obj = paginator.get_page(page_number)
    
    for session in page_obj:
        try:
            session.instructor_profile = session.instructor.instructor_profile
        except InstructorProfile.DoesNotExist:
            session.instructor_profile = None
        
        session.can_book_status, session.can_book_message = session.can_book()
        
        session.total_students_enrolled = Booking.objects.filter(
            session=session,
            status__in=['confirmed', 'completed']
        ).aggregate(total=Sum('num_students'))['total'] or 0
        
        session.session_types_list = session.get_session_types()
    
    context = {
        'sessions': page_obj,
        'available_instructors': available_instructors,
        'available_subjects': available_subjects,
        'search_query': search_query,
        'selected_subjects': [int(s) for s in selected_subjects if s.isdigit()],
        'selected_instructors': selected_instructors,
        'session_type': session_type,
        'min_rating': min_rating,
        'has_group_discount': has_group_discount,
        'sort_by': sort_by,
        'total_count': paginator.count,
    }
    
    return render(request, 'main/sessions_list.html', context)


def session_detail(request, session_id):
    session = get_object_or_404(
        Session.objects.select_related('instructor', 'instructor__instructor_profile', 'subject'),
        id=session_id
    )
    
    try:
        instructor_profile = session.instructor.instructor_profile
    except InstructorProfile.DoesNotExist:
        instructor_profile = None
    
    other_sessions = Session.objects.filter(
        instructor=session.instructor,
        status='active'
    ).exclude(id=session.id).select_related('subject').order_by('-created_at')[:4]
    
    reviews = Review.objects.filter(
        instructor=session.instructor,
        is_approved=True
    ).select_related('student', 'booking').order_by('-created_at')
    
    reviews_paginator = Paginator(reviews, 10)
    reviews_page_number = request.GET.get('reviews_page', 1)
    reviews_page = reviews_paginator.get_page(reviews_page_number)
    
    session.can_book_status, session.can_book_message = session.can_book()
    
    bookings_stats = Booking.objects.filter(
        session=session,
        status__in=['confirmed', 'completed']
    ).aggregate(
        total_bookings=Count('id'),
        total_students=Sum('num_students'),
        avg_group_size=Avg('num_students')
    )
    
    availability_slots = Availability.objects.filter(
        instructor=session.instructor,
        is_available=True
    ).order_by('day_of_week', 'start_time')
    
    has_group_discount = session.subject and session.subject.group_discount_per_student > 0
    
    recent_bookings = Booking.objects.filter(
        session=session,
        status__in=['confirmed', 'completed']
    ).select_related('student').order_by('-created_at')[:5]
    
    for booking in recent_bookings:
        booking.anonymous_name = f"{booking.student.first_name[0]}***" if booking.student.first_name else "Anonymous"
        booking.group_info = f"{booking.num_students} student{'s' if booking.num_students > 1 else ''}"
    
    session_types_list = session.get_session_types()
    
    user_has_booked = False
    if request.user.is_authenticated:
        user_has_booked = Booking.objects.filter(
            session=session,
            student=request.user,
            status__in=['pending', 'confirmed']
        ).exists()
    
    context = {
        'session': session,
        'instructor_profile': instructor_profile,
        'other_sessions': other_sessions,
        'reviews': reviews_page,
        'total_reviews': reviews.count(),
        'bookings_stats': bookings_stats,
        'availability_slots': availability_slots,
        'has_group_discount': has_group_discount,
        'recent_bookings': recent_bookings,
        'session_types_list': session_types_list,
        'user_has_booked': user_has_booked,
    }
    
    return render(request, 'main/session_detail.html', context)


@require_http_methods(["POST"])
def subscribe_newsletter(request):
    email = request.POST.get('email', '').strip()
    
    if not email:
        messages.error(request, 'Please enter a valid email address.')
        return redirect(request.META.get('HTTP_REFERER', 'main:home'))
    
    try:
        subscriber, created = NewsletterSubscriber.objects.get_or_create(
            email=email,
            defaults={'is_active': True}
        )
        
        if created:
            messages.success(request, 'Thank you for subscribing to our newsletter!')
        else:
            if not subscriber.is_active:
                subscriber.is_active = True
                subscriber.save()
                messages.success(request, 'Welcome back! Your subscription has been reactivated.')
            else:
                messages.info(request, 'You are already subscribed to our newsletter.')
    except Exception as e:
        messages.error(request, 'An error occurred. Please try again later.')
    
    return redirect(request.META.get('HTTP_REFERER', 'main:home'))
