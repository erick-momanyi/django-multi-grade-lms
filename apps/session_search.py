"""Session browsing shared by the public catalogue and the student console.

Both surfaces offer the same filters over the same queryset; only the template
differs. Keeping the query here means a filter added in one place shows up in
the other, instead of the two drifting apart.
"""
from django.core.paginator import Paginator
from django.db.models import Count, Q, Sum

from apps.admins.models import Subject
from apps.instructors.models import Booking, InstructorProfile, Session

SORT_CHOICES = [
    ('newest', 'Newest first'),
    ('popular', 'Most booked'),
    ('rating', 'Highest rated'),
    ('title', 'Title A-Z'),
]


def search_sessions(request, per_page=12):
    """Run the browse filters off ``request.GET`` and return template context."""
    sessions = Session.objects.filter(
        status='active'
    ).select_related('instructor', 'instructor__instructor_profile', 'subject')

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
            sessions = sessions.filter(
                instructor__instructor_profile__rating__gte=float(min_rating)
            )
        except ValueError:
            min_rating = ''

    has_group_discount = request.GET.get('has_group_discount', '')
    if has_group_discount:
        sessions = sessions.filter(subject__group_discount_per_student__gt=0)

    sort_by = request.GET.get('sort', 'newest')
    if sort_by == 'popular':
        sessions = sessions.annotate(
            total_bookings=Count('bookings', filter=Q(bookings__status__in=['confirmed', 'completed']))
        ).order_by('-total_bookings', '-created_at')
    elif sort_by == 'rating':
        sessions = sessions.order_by('-instructor__instructor_profile__rating', '-created_at')
    elif sort_by == 'title':
        sessions = sessions.order_by('title')
    else:
        sort_by = 'newest'
        sessions = sessions.order_by('-created_at')

    page_obj = Paginator(sessions, per_page).get_page(request.GET.get('page', 1))

    for session in page_obj:
        try:
            session.instructor_profile = session.instructor.instructor_profile
        except InstructorProfile.DoesNotExist:
            session.instructor_profile = None

        session.can_book_status, session.can_book_message = session.can_book()
        session.total_students_enrolled = Booking.objects.filter(
            session=session, status__in=['confirmed', 'completed']
        ).aggregate(total=Sum('num_students'))['total'] or 0
        session.session_types_list = session.get_session_types()

    available_subjects = Subject.objects.filter(is_active=True).order_by('name')
    available_instructors = InstructorProfile.objects.filter(
        is_approved=True,
        user__instructor_sessions__status='active',
    ).distinct().select_related('user').order_by('user__first_name', 'user__last_name')

    return {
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
        'sort_choices': SORT_CHOICES,
        'total_count': page_obj.paginator.count,
        'has_filters': bool(
            search_query or selected_subjects or selected_instructors
            or session_type or min_rating or has_group_discount
        ),
    }
