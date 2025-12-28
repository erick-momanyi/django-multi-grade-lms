from functools import wraps
from django.shortcuts import redirect
from django.contrib import messages

def instructor_required(view_func):
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('users:login')
        
        if request.user.role != 'instructor':
            messages.error(request, 'Access denied.')
            return redirect('students:dashboard')
        
        try:
            if not request.user.instructor_profile.is_approved:
                return redirect('instructors:pending_approval')
        except AttributeError:
            messages.error(request, 'Instructor profile not found. Please contact support.')
            return redirect('main:home')
        
        return view_func(request, *args, **kwargs)
    return wrapper
