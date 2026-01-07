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
