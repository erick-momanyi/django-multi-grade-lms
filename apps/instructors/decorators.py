from django.shortcuts import redirect
from django.contrib import messages
from functools import wraps


def instructor_required(view_func):
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('users:login')
        if request.user.role != 'instructor':
            messages.error(request, 'Access denied.')
            return redirect('students:dashboard')
        return view_func(request, *args, **kwargs)
    return wrapper
