"""Instructor listing shared by the public directory and the student console.

The counts are the fiddly part. Annotating two Count()s over different
multi-valued joins makes each one multiply the other's rows, so these are
subqueries instead: independent, and correct regardless of how many bookings
or listings an instructor has.
"""
from django.core.paginator import Paginator
from django.db.models import Count, IntegerField, OuterRef, Q, Subquery
from django.db.models.functions import Coalesce

from apps.instructors.models import Booking, InstructorProfile, Session

BOOKED_STATUSES = ['confirmed', 'completed']

SORT_CHOICES = [
    ('popular', 'Most booked'),
    ('rating', 'Highest rated'),
    ('reviews', 'Most reviewed'),
    ('experience', 'Most experienced'),
    ('name', 'Name A-Z'),
]

EXPERIENCE_CHOICES = [
    ('0-1', 'Under a year'),
    ('1-3', '1 to 3 years'),
    ('3-5', '3 to 5 years'),
    ('5+', '5 years or more'),
]


def _counted():
    """Approved instructors, annotated with counts that are actually right."""
    booked = Booking.objects.filter(
        session__instructor=OuterRef('user_id'),
        status__in=BOOKED_STATUSES,
    )
    listings = Session.objects.filter(
        instructor=OuterRef('user_id'), status='active',
    )

    def count_of(qs, group, expr):
        return Coalesce(
            Subquery(
                qs.values(group).annotate(n=expr).values('n')[:1],
                output_field=IntegerField(),
            ),
            0,
        )

    return InstructorProfile.objects.filter(
        user__is_active=True,
        is_approved=True,
    ).select_related('user').annotate(
        bookings_count=count_of(booked, 'session__instructor', Count('id')),
        students_count=count_of(booked, 'session__instructor', Count('student_id', distinct=True)),
        sessions_count=count_of(listings, 'instructor', Count('id')),
    )


def instructor_directory(request, per_page=12):
    """Filter, sort and paginate the directory from ``request.GET``."""
    qs = _counted()

    search_query = request.GET.get('search', '').strip()
    if search_query:
        qs = qs.filter(
            Q(user__first_name__icontains=search_query) |
            Q(user__last_name__icontains=search_query) |
            Q(specialization__icontains=search_query) |
            Q(bio__icontains=search_query)
        )

    experience = request.GET.get('experience', '')
    bounds = {
        '5+': {'experience_years__gte': 5},
        '3-5': {'experience_years__gte': 3, 'experience_years__lt': 5},
        '1-3': {'experience_years__gte': 1, 'experience_years__lt': 3},
        '0-1': {'experience_years__lt': 1},
    }
    if experience in bounds:
        qs = qs.filter(**bounds[experience])
    else:
        experience = ''

    min_rating = request.GET.get('min_rating', '')
    if min_rating:
        try:
            qs = qs.filter(rating__gte=float(min_rating))
        except ValueError:
            min_rating = ''

    available_now = request.GET.get('available_now', '')
    if available_now:
        qs = qs.filter(sessions_count__gt=0)

    sort_by = request.GET.get('sort', 'popular')
    orderings = {
        'rating': ('-rating', '-total_reviews'),
        'reviews': ('-total_reviews', '-rating'),
        'students': ('-students_count', '-rating'),
        'experience': ('-experience_years', '-rating'),
        'name': ('user__first_name', 'user__last_name'),
    }
    if sort_by in orderings:
        qs = qs.order_by(*orderings[sort_by])
    else:
        sort_by = 'popular'
        qs = qs.order_by('-bookings_count', '-rating', '-total_reviews')

    page_obj = Paginator(qs, per_page).get_page(request.GET.get('page', 1))
    for profile in page_obj:
        profile.languages_list = profile.get_languages_list()

    return {
        'instructors': page_obj,
        'total_count': page_obj.paginator.count,
        'search_query': search_query,
        'experience': experience,
        'experience_choices': EXPERIENCE_CHOICES,
        'min_rating': min_rating,
        'available_now': available_now,
        'sort_by': sort_by,
        'sort_choices': SORT_CHOICES,
        'has_filters': bool(search_query or experience or min_rating or available_now),
    }
