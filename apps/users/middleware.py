from django.shortcuts import redirect
from django.urls import reverse
from django.utils import timezone
from datetime import timedelta

class AutoLockMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
        self.lock_timeout = timedelta(minutes=15)
        self.exempt_urls = [
            reverse('users:lock_screen'),
            reverse('users:login'),
            reverse('users:logout'),
            reverse('users:signup'),
        ]
    
    def __call__(self, request):
        if request.user.is_authenticated:
            current_time = timezone.now()
            last_activity = request.session.get('last_activity')
            
            if request.path not in self.exempt_urls and not request.path.startswith('/static/'):
                if last_activity:
                    last_activity_time = timezone.datetime.fromisoformat(last_activity)
                    if timezone.is_naive(last_activity_time):
                        last_activity_time = timezone.make_aware(last_activity_time)
                    
                    if current_time - last_activity_time > self.lock_timeout:
                        return redirect(f"{reverse('users:lock_screen')}?next={request.path}")
                
                request.session['last_activity'] = current_time.isoformat()
        
        response = self.get_response(request)
        return response
