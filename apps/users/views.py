from django.shortcuts import render, redirect
from django.contrib.auth import login, authenticate, logout
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import HttpResponse
from .models import Account
from django.utils import timezone


def custom_login(request):
    if request.user.is_authenticated:
        if request.user.role == 'admin':
            return redirect('admins:dashboard')
        elif request.user.role == 'instructor':
            return redirect('instructors:dashboard')
        elif request.user.role == 'student':
            return redirect('students:dashboard')
        return redirect('main:home')
    
    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')
        remember_me = request.POST.get('remember_me')
        
        print(f"Login attempt for username/email: {username}, remember_me: {remember_me}")
        
        user = authenticate(request, username=username, password=password)
        
        print(f"Authentication result: {user}")
        
        if user is not None:
            if user.is_active:
                login(request, user)
                messages.success(request, f"Welcome back, {user.get_full_name}! You have successfully logged in.")
                
                if remember_me:
                    request.session.set_expiry(1209600)
                else:
                    request.session.set_expiry(0)
                
                next_page = request.GET.get('next')
                if next_page:
                    return redirect(next_page)
                
                if user.role == 'instructor':
                    return redirect('instructors:dashboard')
                elif user.role == 'student':
                    return redirect('students:dashboard')
                elif user.role == 'admin':
                    return redirect('admins:dashboard')
                
                return redirect('main:home')
            else:
                messages.error(request, "Your account is inactive. Please contact support.")
        else:
            messages.error(request, "Invalid email/username or password. Please try again.")
    
    return render(request, 'users/login.html')

def custom_signup(request):
    if request.user.is_authenticated:
        return redirect('main:home')
    
    if request.method == 'POST':
        first_name = request.POST.get('first_name')
        last_name = request.POST.get('last_name')
        email = request.POST.get('email')
        password1 = request.POST.get('password1')
        password2 = request.POST.get('password2')
        role = request.POST.get('role')
        terms = request.POST.get('terms')
        
        errors = {}
        
        if not terms:
            messages.error(request, 'You must agree to the Terms of Service and Privacy Policy.')
            return render(request, 'users/signup.html', {'form': request.POST})
        
        if password1 != password2:
            errors['password2'] = 'Passwords do not match.'
        
        if len(password1) < 8:
            errors['password1'] = 'Password must be at least 8 characters long.'
        
        if Account.objects.filter(email=email).exists():
            errors['email'] = 'Email already exists.'
    
        
        if not role or role not in ['student', 'instructor', 'parent']:
            errors['role'] = 'Please select a valid role.'
        
        if errors:
            for field, error in errors.items():
                messages.error(request, error)
            return render(request, 'users/signup.html', {'form': request.POST})
        
        user = Account.objects.create_user(
            email=email,
            password=password1,
            first_name=first_name,
            last_name=last_name,
            role=role
        )
        
        if role == 'instructor':
            from apps.instructors.models import InstructorProfile
            InstructorProfile.objects.create(
                user=user,
                subjects='',
                hourly_rate=0.00,
                is_approved=False
            )
        
        login(request, user)
        messages.success(request, f'Welcome to Levchary, {user.get_full_name}! Your account has been created successfully.')
        
        if role == 'instructor':
            return redirect('instructors:pending_approval')
        elif role == 'student':
            return redirect('students:dashboard')
        elif user.is_admin:
            return redirect('admins:dashboard')
        else:
            return redirect('main:home')
    
    return render(request, 'users/signup.html')


def custom_logout(request):
    user_name = request.user.get_full_name if request.user.is_authenticated else "User"
    logout(request)
    messages.info(request, f"Goodbye {user_name}! You have been logged out successfully.")
    return redirect('main:home')


@login_required
def profile(request):
    return render(request, 'users/profile.html')


@login_required
def dashboard(request):
    if request.user.role == 'instructor':
        return redirect('instructors:dashboard')
    elif request.user.role == 'student':
        return redirect('students:dashboard')
    elif request.user.role == 'admin':
        return redirect('admins:dashboard')
    
    return render(request, 'users/dashboard.html')


@login_required
def edit_profile(request):
    return HttpResponse("Edit Profile Page - Update your personal information")


@login_required
def change_password(request):
    return HttpResponse("Change Password Page - Update your account password")


def instructor_list(request):
    return HttpResponse("Instructor List Page - Browse all available instructors")


def instructor_detail(request, pk):
    return HttpResponse(f"Instructor Detail Page - Viewing instructor #{pk}")


def student_list(request):
    return HttpResponse("Student List Page - Browse all students (Admin only)")


def student_detail(request, pk):
    return HttpResponse(f"Student Detail Page - Viewing student #{pk}")


@login_required
def become_instructor(request):
    return HttpResponse("Become an Instructor Page - Apply to teach on our platform")

@login_required
def sessions_redirect(request):
    if request.user.role == 'student':
        return redirect('students:sessions')
    elif request.user.role == 'instructor':
        return redirect('instructors:sessions')
    elif request.user.is_superuser:
        return redirect('admins:sessions')
    return redirect('main:home')
    

@login_required
def tickets(request):
    if request.user.role == 'student':
        return redirect('students:tickets')
    elif request.user.role == 'instructor':
        return redirect('instructors:tickets')
    elif request.user.is_superuser:
        return redirect('admins:tickets')
    return redirect('main:home')

@login_required
def lock_screen(request):
    if request.method == 'POST':
        password = request.POST.get('password')
        user = authenticate(request, username=request.user.email, password=password)
        
        if user is not None:
            login(request, user)
            request.session['last_activity'] = timezone.now().isoformat()
            messages.success(request, 'Welcome back!')
            
            next_url = request.GET.get('next')
            if next_url:
                return redirect(next_url)
            
            if user.role == 'admin':
                return redirect('admins:dashboard')
            elif user.role == 'instructor':
                return redirect('instructors:dashboard')
            elif user.role == 'student':
                return redirect('students:dashboard')
            else:
                return redirect('main:home')
        else:
            messages.error(request, 'Invalid password. Please try again.')
            return redirect('users:lock_screen')
    
    context = {
        'user': request.user,
    }
    return render(request, 'users/lock_screen.html', context)
