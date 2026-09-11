from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.contrib import messages
from django.db.models import Q, Count, Sum, Avg, OuterRef, Subquery, IntegerField
from django.db.models.functions import Coalesce
from django.core.paginator import Paginator
from django.views.decorators.http import require_http_methods
from .models import ContactMessage, FAQ, NewsletterSubscriber, LegalContent
from apps.instructors.models import Session, InstructorProfile, Review, Booking, Availability, Education, Experience
from apps.users.models import Favorite
from apps.admins.models import Subject
from apps.session_search import search_sessions
from apps.instructor_directory import instructor_directory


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
    # Signed-in students read the directory inside their console, the same
    # handover the session catalogue does.
    if _goes_to_console(request.user):
        query = request.GET.urlencode()
        return redirect(
            f"{reverse('students:instructors')}?{query}" if query else 'students:instructors'
        )

    return render(request, 'main/instructors.html', instructor_directory(request))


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


def _goes_to_console(user):
    """True for a signed-in student whose console will actually let them in."""
    return bool(
        user.is_authenticated
        and user.role == 'student'
        and getattr(user, 'is_verified', False)
    )


def sessions_list(request):
    # Signed-in students browse and book from inside their own console, so the
    # public catalogue hands them over rather than showing a second, different
    # version of the same list. Unverified accounts stay here: the console would
    # only bounce them to the verify-email page.
    if _goes_to_console(request.user):
        query = request.GET.urlencode()
        return redirect(f"{reverse('students:browse')}?{query}" if query else 'students:browse')

    return render(request, 'main/sessions_list.html', search_sessions(request))


def session_detail(request, session_id):
    # Same handover as the catalogue: a signed-in student reads the session in
    # their console, where the Book button leads straight into checkout.
    if _goes_to_console(request.user):
        return redirect('students:session_detail', session_id=session_id)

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
