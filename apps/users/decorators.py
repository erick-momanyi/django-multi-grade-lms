from functools import wraps
from django.shortcuts import redirect
from django.contrib import messages


def instructor_required(view_func):
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            messages.info(request, 'Please log in to access this page.')
            return redirect('users:login')
        
        # Check if email is verified
        if not request.user.is_verified:
            messages.warning(request, 'Please verify your email address to access this page.')
            return redirect('users:signup_success')
        
        if request.user.role != 'instructor':
            messages.error(request, 'Access denied. This page is only accessible to instructors.')
            return redirect('students:dashboard' if request.user.role == 'student' else 'main:home')
        
        try:
            if not request.user.instructor_profile.is_approved:
                messages.info(request, 'Your instructor application is still pending approval.')
                return redirect('instructors:pending_approval')
        except AttributeError:
            messages.error(request, 'Instructor profile not found. Please contact support.')
            return redirect('main:home')
        
        return view_func(request, *args, **kwargs)
    return wrapper


def student_required(view_func):
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            messages.info(request, 'Please log in to access this page.')
            return redirect('users:login')
        
        # Check if email is verified
        if not request.user.is_verified:
            messages.warning(request, 'Please verify your email address to access this page.')
            return redirect('users:signup_success')
        
        if request.user.role != 'student':
            messages.error(request, 'Access denied. This page is only accessible to students.')
            return redirect('instructors:dashboard' if request.user.role == 'instructor' else 'main:home')
        
        return view_func(request, *args, **kwargs)
    return wrapper


def parent_required(view_func):
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            messages.info(request, 'Please log in to access this page.')
            return redirect('users:login')
        
        # Check if email is verified
        if not request.user.is_verified:
            messages.warning(request, 'Please verify your email address to access this page.')
            return redirect('users:signup_success')
        
        if request.user.role != 'parent':
            messages.error(request, 'Access denied. This page is only accessible to parents.')
            return redirect('students:dashboard' if request.user.role == 'student' else 'main:home')
        
        return view_func(request, *args, **kwargs)
    return wrapper


def verified_user_required(view_func):
    """
    Decorator to ensure user is authenticated and email is verified.
    Use this for pages that require verification but not a specific role.
    """
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            messages.info(request, 'Please log in to access this page.')
            return redirect('users:login')
        
        if not request.user.is_verified:
            messages.warning(request, 'Please verify your email address to continue.')
            return redirect('users:signup_success')
        
        return view_func(request, *args, **kwargs)
    return wrapper


def admin_required(view_func):
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            messages.info(request, 'Please log in to access this page.')
            return redirect('users:login')
        
        if not request.user.is_verified:
            messages.warning(request, 'Please verify your email address to access this page.')
            return redirect('users:signup_success')
        
        if not request.user.is_admin:
            messages.error(request, 'Access denied. Admin privileges required.')
            return redirect('main:home')
        
        return view_func(request, *args, **kwargs)
    return wrapper
