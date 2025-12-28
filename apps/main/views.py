from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.http import HttpResponse
from django.db.models import Q, Count, Sum, Avg
from django.core.paginator import Paginator
from .models import ContactMessage, FAQ, NewsletterSubscriber
from apps.instructors.models import Session, InstructorProfile, Review, Booking, Availability, Education, Experience
from apps.users.models import Favorite

def home(request):
    # messages.info(request, "Welcome to the Home Page!")
    return render(request, 'main/home.html')


def about(request):
    return render(request, 'main/about.html')


def contact(request):
    if request.method == 'POST':
        name = request.POST.get('name')
        email = request.POST.get('email')
        phone = request.POST.get('phone', '')
        subject = request.POST.get('subject', '')
        message = request.POST.get('message')
        
        # Validate required fields
        if not name or not email or not message:
            messages.error(request, 'Please fill in all required fields.')
            return redirect('main:contact')
        
        # Create contact message
        ContactMessage.objects.create(
            name=name,
            email=email,
            phone=phone,
            message=f"Subject: {subject}\n\n{message}" if subject else message
        )
        
        messages.success(request, 'Thank you for contacting us! We will get back to you soon.')
        return redirect('main:contact')
    
    return render(request, 'main/contact.html')


def faq(request):
    from .models import FAQ
    faqs = FAQ.objects.filter(is_active=True).order_by('order', 'id')
    return render(request, 'main/faq.html', {'faqs': faqs})


def pricing(request):
    return HttpResponse("Pricing Page - View our pricing plans and packages")


def how_it_works(request):
    return HttpResponse("How It Works Page - Learn how our platform works")


def terms(request):
    from .models import LegalContent
    try:
        terms_content = LegalContent.objects.get(page_type='terms', is_active=True)
    except LegalContent.DoesNotExist:
        terms_content = None
    return render(request, 'main/terms.html', {'content': terms_content})


def privacy(request):
    from .models import LegalContent
    try:
        privacy_content = LegalContent.objects.get(page_type='privacy', is_active=True)
    except LegalContent.DoesNotExist:
        privacy_content = None
    return render(request, 'main/privacy.html', {'content': privacy_content})

def instructors(request):
    # Base queryset
    instructors_list = InstructorProfile.objects.filter(
        user__is_active=True,
        is_approved=True
    ).select_related('user').annotate(
        sessions_count=Count('user__instructor_sessions', filter=Q(user__instructor_sessions__status='active')),
        students_count=Count('user__instructor_sessions__bookings__student', distinct=True),
        hours_count=Sum('user__instructor_sessions__duration') / 60
    )
    
    # Search filter
    search_query = request.GET.get('search', '')
    if search_query:
        instructors_list = instructors_list.filter(
            Q(user__first_name__icontains=search_query) |
            Q(user__last_name__icontains=search_query) |
            Q(subjects__icontains=search_query) |
            Q(specialization__icontains=search_query) |
            Q(bio__icontains=search_query)
        )
    
    # Sessions filter (from Session model - what instructors teach)
    selected_sessions = request.GET.getlist('sessions')
    if selected_sessions:
        for session in selected_sessions:
            instructors_list = instructors_list.filter(
                user__instructor_sessions__subject__icontains=session,
                user__instructor_sessions__status='active'
            ).distinct()
    
    # Subjects filter (from InstructorProfile - their expertise areas)
    selected_subjects = request.GET.getlist('subjects')
    if selected_subjects:
        for subject in selected_subjects:
            instructors_list = instructors_list.filter(subjects__icontains=subject)
    
    # Experience filter
    experience = request.GET.get('experience', '')
    if experience == '5+':
        instructors_list = instructors_list.filter(experience_years__gte=5)
    elif experience == '3-5':
        instructors_list = instructors_list.filter(experience_years__gte=3, experience_years__lt=5)
    elif experience == '1-3':
        instructors_list = instructors_list.filter(experience_years__gte=1, experience_years__lt=3)
    
    # Rating filter
    min_rating = request.GET.get('min_rating', '')
    if min_rating:
        try:
            min_rating_float = float(min_rating)
            instructors_list = instructors_list.filter(rating__gte=min_rating_float)
        except ValueError:
            pass
    
    # Price range filter
    min_price = request.GET.get('min_price', '0')
    max_price = request.GET.get('max_price', '200')
    if min_price and max_price:
        try:
            min_price_float = float(min_price)
            max_price_float = float(max_price)
            instructors_list = instructors_list.filter(
                user__instructor_sessions__base_price__gte=min_price_float,
                user__instructor_sessions__base_price__lte=max_price_float,
                user__instructor_sessions__status='active'
            ).distinct()
        except ValueError:
            pass
    
    # Availability filter
    available_now = request.GET.get('available_now', '')
    if available_now:
        instructors_list = instructors_list.filter(
            user__instructor_sessions__status='active'
        ).distinct()
    
    # Sorting
    sort_by = request.GET.get('sort', 'popular')
    if sort_by == 'rating':
        instructors_list = instructors_list.order_by('-rating', '-total_reviews')
    elif sort_by == 'reviews':
        instructors_list = instructors_list.order_by('-total_reviews', '-rating')
    elif sort_by == 'students':
        instructors_list = instructors_list.order_by('-students_count', '-rating')
    elif sort_by == 'experience':
        instructors_list = instructors_list.order_by('-experience_years', '-rating')
    elif sort_by == 'price_low':
        instructors_list = instructors_list.order_by('hourly_rate')
    elif sort_by == 'price_high':
        instructors_list = instructors_list.order_by('-hourly_rate')
    else:  # popular
        instructors_list = instructors_list.order_by('-students_count', '-rating', '-total_reviews')
    
    # Get unique sessions (what instructors teach)
    available_sessions = Session.objects.filter(
        status='active'
    ).values_list('subject', flat=True).distinct().order_by('subject')
    
    # Get unique subjects from instructor profiles (their expertise)
    all_instructors = InstructorProfile.objects.filter(
        user__is_active=True,
        is_approved=True
    ).exclude(subjects='')
    
    available_subjects = set()
    for instructor in all_instructors:
        if instructor.subjects:
            subjects = [s.strip() for s in instructor.subjects.split(',')]
            available_subjects.update(subjects)
    
    available_subjects = sorted(available_subjects)
    
    # Pagination
    paginator = Paginator(instructors_list, 9)
    page_number = request.GET.get('page', 1)
    instructors_page = paginator.get_page(page_number)
    
    # Add subjects_list to each instructor
    for instructor in instructors_page:
        if instructor.subjects:
            instructor.subjects_list = [s.strip() for s in instructor.subjects.split(',')]
        else:
            instructor.subjects_list = []
    
    context = {
        'instructors': instructors_page,
        'total_count': paginator.count,
        'search_query': search_query,
        'available_sessions': available_sessions,
        'selected_sessions': selected_sessions,
        'available_subjects': available_subjects,
        'selected_subjects': selected_subjects,
        'experience': experience,
        'min_rating': min_rating,
        'min_price': min_price if min_price else '0',
        'max_price': max_price if max_price else '200',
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
    ).order_by('-created_at')[:6]
    
    education_list = Education.objects.filter(user=instructor.user).order_by('-to_date')
    
    experience_list = Experience.objects.filter(user=instructor.user).order_by('-to_date')
    
    total_sessions = Session.objects.filter(
        instructor=instructor.user,
        status='active'
    ).count()
    
    total_students = instructor.get_unique_students_count()
    
    subjects = instructor.get_subjects_list()
    languages = instructor.get_languages_list()
    
    certifications = instructor.certifications.split(',') if instructor.certifications else []
    
    is_favorite = False
    if request.user.is_authenticated:
        is_favorite = Favorite.objects.filter(
            student=request.user,
            instructor=instructor.user
        ).exists()
    
    context = {
        'instructor': instructor,
        'sessions': sessions,
        'education_list': education_list,
        'experience_list': experience_list,
        'total_sessions': total_sessions,
        'total_students': total_students,
        'subjects': subjects,
        'languages': languages,
        'certifications': certifications,
        'is_favorite': is_favorite,
    }
    
    return render(request, 'main/instructor_detail.html', context)

def sessions_list(request):
    sessions = Session.objects.filter(
        status='active'
    ).select_related('instructor', 'instructor__instructor_profile').order_by('-created_at')
    
    search_query = request.GET.get('search', '')
    selected_subjects = request.GET.getlist('subjects')
    selected_instructors = request.GET.getlist('instructors')
    duration = request.GET.get('duration', '')
    min_rating = request.GET.get('min_rating', '')
    min_price = request.GET.get('min_price', '0')
    max_price = request.GET.get('max_price', '500')
    has_group_discount = request.GET.get('has_group_discount', '')
    sort_by = request.GET.get('sort', 'newest')
    
    if search_query:
        sessions = sessions.filter(
            Q(subject__icontains=search_query) |
            Q(description__icontains=search_query) |
            Q(instructor__first_name__icontains=search_query) |
            Q(instructor__last_name__icontains=search_query)
        )
    
    if selected_subjects:
        subject_query = Q()
        for subject in selected_subjects:
            subject_query |= Q(instructor__instructor_profile__subjects__icontains=subject)
        sessions = sessions.filter(subject_query)
    
    if selected_instructors:
        sessions = sessions.filter(instructor_id__in=selected_instructors)
    
    if duration == '30':
        sessions = sessions.filter(duration=30)
    elif duration == '60':
        sessions = sessions.filter(duration=60)
    elif duration == '90':
        sessions = sessions.filter(duration=90)
    elif duration == '120+':
        sessions = sessions.filter(duration__gte=120)
    
    if min_rating:
        try:
            min_rating_float = float(min_rating)
            sessions = sessions.filter(instructor__instructor_profile__rating__gte=min_rating_float)
        except ValueError:
            pass
    
    if has_group_discount:
        sessions = sessions.filter(group_discount_per_student__gt=0)
    
    if min_price:
        try:
            sessions = sessions.filter(base_price__gte=float(min_price))
        except ValueError:
            pass
    
    if max_price:
        try:
            sessions = sessions.filter(base_price__lte=float(max_price))
        except ValueError:
            pass
    
    if sort_by == 'price_low':
        sessions = sessions.order_by('base_price')
    elif sort_by == 'price_high':
        sessions = sessions.order_by('-base_price')
    elif sort_by == 'newest':
        sessions = sessions.order_by('-created_at')
    elif sort_by == 'popular':
        sessions = sessions.annotate(
            total_students=Sum(
                'bookings__num_students',
                filter=Q(bookings__status__in=['confirmed', 'completed'])
            )
        ).order_by('-total_students')
    elif sort_by == 'rating':
        sessions = sessions.order_by('-instructor__instructor_profile__rating')
    elif sort_by == 'duration_short':
        sessions = sessions.order_by('duration')
    elif sort_by == 'duration_long':
        sessions = sessions.order_by('-duration')
    
    all_instructors = InstructorProfile.objects.filter(
        is_approved=True,
        user__is_active=True
    ).exclude(subjects='')
    
    available_subjects = set()
    for instructor in all_instructors:
        if instructor.subjects:
            subjects = [s.strip() for s in instructor.subjects.split(',')]
            available_subjects.update(subjects)
    
    available_subjects = sorted(available_subjects)
    
    instructors = InstructorProfile.objects.filter(
        is_approved=True,
        user__instructor_sessions__status='active'
    ).distinct().select_related('user')
    
    paginator = Paginator(sessions, 9)
    page_number = request.GET.get('page', 1)
    page_obj = paginator.get_page(page_number)
    
    for session in page_obj:
        try:
            session.instructor_profile = session.instructor.instructor_profile
        except:
            session.instructor_profile = None
        
        session.duration_hours = session.get_duration_hours()
        session.can_book_status, session.can_book_message = session.can_book()
        
        session.total_students_enrolled = Booking.objects.filter(
            session=session,
            status__in=['confirmed', 'completed']
        ).aggregate(total=Sum('num_students'))['total'] or 0
        
        session.pricing_examples = []
        if session.group_discount_per_student > 0:
            for num_students in [1, 2, 3, 5]:
                total, discount_pct, discount_amt, per_student = session.get_price_for_group(num_students)
                session.pricing_examples.append({
                    'num_students': num_students,
                    'total_price': total,
                    'price_per_student': per_student,
                    'discount_percentage': discount_pct,
                    'savings': discount_amt
                })
    
    context = {
        'sessions': page_obj,
        'instructors': instructors,
        'available_subjects': available_subjects,
        'search_query': search_query,
        'selected_subjects': selected_subjects,
        'selected_instructors': selected_instructors,
        'duration': duration,
        'min_rating': min_rating,
        'has_group_discount': has_group_discount,
        'sort_by': sort_by,
        'total_count': paginator.count,
        'min_price': min_price if min_price else '0',
        'max_price': max_price if max_price else '500',
    }
    
    return render(request, 'main/sessions_list.html', context)

def session_detail(request, session_id):
    """Display session details with flexible individual/group booking"""
    session = get_object_or_404(
        Session.objects.select_related('instructor', 'instructor__instructor_profile'),
        id=session_id
    )
    
    # Get instructor profile
    try:
        instructor_profile = session.instructor.instructor_profile
    except:
        instructor_profile = None
    
    # Get instructor's other active sessions
    other_sessions = Session.objects.filter(
        instructor=session.instructor,
        status='active'
    ).exclude(id=session.id).order_by('-created_at')[:3]
    
    # Get reviews for this instructor
    reviews = Review.objects.filter(
        instructor=session.instructor,
        is_approved=True
    ).select_related('student', 'booking').order_by('-created_at')[:5]
    
    # Calculate session details
    session.duration_hours = session.get_duration_hours()
    session.can_book_status, session.can_book_message = session.can_book()
    
    # Get pricing breakdown for different group sizes
    # Show pricing examples for 1-6 students to help users understand discounts
    pricing_table = []
    max_students_to_show = 6
    
    for num_students in range(1, max_students_to_show + 1):
        total_price, discount_pct, discount_amt, price_per_student = session.get_price_for_group(num_students)
        
        pricing_table.append({
            'num_students': num_students,
            'base_total': session.base_price * num_students,
            'discount_percentage': discount_pct,
            'discount_amount': discount_amt,
            'total_price': total_price,
            'price_per_student': price_per_student,
            'savings_per_student': session.base_price - price_per_student,
            'total_savings': discount_amt,
        })
    
    # Get completed bookings statistics
    bookings_stats = Booking.objects.filter(
        session=session,
        status__in=['confirmed', 'completed']
    ).aggregate(
        total_bookings=Count('id'),
        total_students=Sum('num_students'),
        avg_group_size=Avg('num_students')
    )
    
    # Get instructor's availability for booking
    availability_slots = Availability.objects.filter(
        instructor=session.instructor,
        is_available=True
    ).order_by('day_of_week', 'start_time')
    
    # Calculate if group discount is available
    has_group_discount = session.group_discount_per_student > 0
    
    # Recent bookings for social proof (anonymized)
    recent_bookings = Booking.objects.filter(
        session=session,
        status__in=['confirmed', 'completed']
    ).select_related('student').order_by('-created_at')[:5]
    
    # Anonymize student names for privacy
    for booking in recent_bookings:
        booking.anonymous_name = f"{booking.student.first_name[0]}***"
        booking.group_info = f"{booking.num_students} student{'s' if booking.num_students > 1 else ''}"
    
    context = {
        'session': session,
        'instructor_profile': instructor_profile,
        'other_sessions': other_sessions,
        'reviews': reviews,
        'total_reviews': reviews.count(),
        'bookings_stats': bookings_stats,
        'availability_slots': availability_slots,
        'pricing_table': pricing_table,
        'has_group_discount': has_group_discount,
        'recent_bookings': recent_bookings,
    }
    
    return render(request, 'main/session_detail.html', context)

def subscribe_newsletter(request):
    if request.method == 'POST':
        email = request.POST.get('email', '').strip()
        print(f"Newsletter subscription attempt with email: {email}")
        if email:
            subscriber, created = NewsletterSubscriber.objects.get_or_create(email=email)
            if created:
                messages.success(request, 'Thank you for subscribing to our newsletter!')
            else:
                messages.info(request, 'You are already subscribed to our newsletter.')
        else:
            messages.error(request, 'Please enter a valid email address.')
        return redirect(request.META.get('HTTP_REFERER', 'main:home'))
    else:
        return redirect('main:home')