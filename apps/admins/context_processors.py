from django.utils import timezone
from django.db.models import Q
from apps.admins.models import Announcement, AnnouncementRead

def announcements(request):
    if request.user.is_authenticated:
        now = timezone.now()
        
        if request.user.role == 'instructor':
            user_type = 'instructors'
        elif request.user.role == 'student':
            user_type = 'students'
        else:
            return {'unread_announcements_count': 0}
        
        read_announcement_ids = AnnouncementRead.objects.filter(
            user=request.user
        ).values_list('announcement_id', flat=True)
        
        unread_count = Announcement.objects.filter(
            Q(target_audience=user_type) | Q(target_audience='all'),
            is_active=True,
            expires_at__gt=now
        ).exclude(id__in=read_announcement_ids).count()
        
        return {
            'unread_announcements_count': unread_count
        }
    
    return {'unread_announcements_count': 0}


def admin_queues(request):
    """Sidebar queue counts, so the nav badges read the same on every admin page."""
    user = getattr(request, 'user', None)
    if not (user and user.is_authenticated and (user.is_superuser or user.is_admin)):
        return {}

    from apps.instructors.models import InstructorProfile, InstructorDocument, PayoutRequest
    from apps.users.models import SupportTicket

    return {
        'pending_instructors': InstructorProfile.objects.filter(is_approved=False).count(),
        'pending_documents': InstructorDocument.objects.filter(status='pending').count(),
        'pending_payouts': PayoutRequest.objects.filter(status='pending').count(),
        'open_support_tickets': SupportTicket.objects.filter(status__in=['opened', 'inprogress']).count(),
    }


def dashboard_queues(request):
    """Sidebar badge counts for the instructor and student consoles.

    Individual views never supplied these, so the badges never rendered.
    Providing them here keeps the nav consistent on every page.
    """
    user = getattr(request, 'user', None)
    if not (user and user.is_authenticated):
        return {}

    from django.utils import timezone
    from apps.instructors.models import Booking
    from apps.users.models import SupportTicket

    open_tickets = SupportTicket.objects.filter(
        user=user, status__in=['opened', 'inprogress']
    ).count()

    if user.role == 'instructor':
        return {
            'open_tickets_count': open_tickets,
            'pending_bookings_count': Booking.objects.filter(
                session__instructor=user, status__in=['pending', 'confirmed']
            ).count(),
        }

    if user.role == 'student':
        return {
            'open_tickets_count': open_tickets,
            'upcoming_sessions_count': Booking.objects.filter(
                student=user,
                status__in=['pending', 'confirmed'],
                scheduled_date__gte=timezone.localdate(),
            ).count(),
        }

    return {}
