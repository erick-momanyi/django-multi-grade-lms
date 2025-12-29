from django.shortcuts import render, redirect
from django.contrib.auth import login, authenticate, logout
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import HttpResponse
from .models import Account
from django.utils import timezone
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.utils.html import strip_tags
from django.utils.http import urlsafe_base64_encode, urlsafe_base64_decode
from django.utils.encoding import force_bytes, force_str
from django.conf import settings
from django.core.mail import EmailMultiAlternatives
import logging
from decimal import Decimal
from django.db.models import Sum
from apps.instructors.models import Booking
from apps.users.models import AccountDeletionLog
from apps.users.tokens import email_verification_token
from django.urls import reverse
from django.contrib.auth.tokens import default_token_generator
from django.contrib.auth import update_session_auth_hash

logger = logging.getLogger(__name__)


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
            role=role,
            is_verified=False
        )
        
        if role == 'instructor':
            from apps.instructors.models import InstructorProfile
            InstructorProfile.objects.create(
                user=user,
                subjects='',
                hourly_rate=0.00,
                is_approved=False
            )
        
        # Generate verification token BEFORE logging in
        token = email_verification_token.make_token(user)
        uid = urlsafe_base64_encode(force_bytes(user.pk))
        
        # Build verification URL
        verification_url = request.build_absolute_uri(
            f'/account/verify-email/{uid}/{token}/'
        )
        
        # Send verification email
        try:
            context = {
                'user': user,
                'verification_url': verification_url,
                'current_year': timezone.now().year,
            }
            
            html_content = render_to_string('emails/verification_email.html', context)
            text_content = strip_tags(html_content)
            
            subject = 'Verify Your Levchary Account'
            from_email = settings.EMAIL_HOST_USER
            
            email_message = EmailMultiAlternatives(
                subject=subject,
                body=text_content,
                from_email=from_email,
                to=[user.email],
                reply_to=[from_email]
            )
            
            email_message.attach_alternative(html_content, "text/html")
            email_message.send(fail_silently=False)
            
            logger.info(f"Verification email sent successfully to {user.email}")
            
        except Exception as e:
            logger.error(f"Error sending verification email to {user.email}: {str(e)}")
            print(f"Error sending verification email: {e}")
        
        # Log the user in AFTER generating and sending the token
        # Use backend parameter to avoid authentication issues
        login(request, user, backend='django.contrib.auth.backends.ModelBackend')
        
        return redirect('users:signup_success')
    
    return render(request, 'users/signup.html')


def signup_success(request):
    if not request.user.is_authenticated:
        return redirect('users:login')
    
    context = {
        'user': request.user,
    }
    return render(request, 'users/signup_success.html', context)


def verify_email(request, uidb64, token):
    try:
        uid = force_str(urlsafe_base64_decode(uidb64))
        user = Account.objects.get(pk=uid)
    except (TypeError, ValueError, OverflowError, Account.DoesNotExist):
        user = None
        messages.error(request, 'Invalid verification link.')
        return redirect('users:login')
    
    if user is not None and email_verification_token.check_token(user, token):
        user.is_verified = True
        user.save()
        
        messages.success(request, 'Your email has been verified successfully! You can now access all features.')
        
        # Log the user in if they're not already logged in
        if not request.user.is_authenticated:
            login(request, user, backend='django.contrib.auth.backends.ModelBackend')
        
        if user.role == 'instructor':
            return redirect('instructors:pending_approval')
        elif user.role == 'student':
            return redirect('students:dashboard')
        else:
            return redirect('main:home')
    else:
        messages.error(request, 'The verification link is invalid or has expired. Please request a new verification email.')
        
        # If user is logged in, redirect to resend page
        if request.user.is_authenticated and request.user == user:
            return redirect('users:signup_success')
        
        return redirect('users:login')


def resend_verification_email(request):
    if not request.user.is_authenticated:
        messages.error(request, 'Please log in to resend verification email.')
        return redirect('users:login')
    
    user = request.user
    
    if user.is_verified:
        messages.info(request, 'Your email is already verified.')
        return redirect('main:home')
    
    # Generate new verification token
    token = email_verification_token.make_token(user)
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    
    # Build verification URL
    verification_url = request.build_absolute_uri(
        f'/account/verify-email/{uid}/{token}/'
    )
    
    # Send verification email
    try:
        context = {
            'user': user,
            'verification_url': verification_url,
            'current_year': timezone.now().year,
        }
        
        html_content = render_to_string('emails/verification_email.html', context)
        text_content = strip_tags(html_content)
        
        subject = 'Verify Your Levchary Account'
        from_email = settings.EMAIL_HOST_USER
        
        email_message = EmailMultiAlternatives(
            subject=subject,
            body=text_content,
            from_email=from_email,
            to=[user.email],
            reply_to=[from_email]
        )
        
        email_message.attach_alternative(html_content, "text/html")
        email_message.send(fail_silently=False)
        
        logger.info(f"Verification email resent successfully to {user.email}")
        messages.success(request, 'Verification email has been resent. Please check your inbox.')
        
    except Exception as e:
        logger.error(f"Error resending verification email to {user.email}: {str(e)}")
        messages.error(request, 'Failed to send verification email. Please try again later.')
        print(f"Error sending verification email: {e}")
    
    return redirect('users:signup_success')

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

@login_required
def delete_account(request):
    reason = request.POST.get('reason')
    other_reason = request.POST.get('other_reason', '')
    
    user = request.user
    
    # Calculate user statistics
    total_sessions = Booking.objects.filter(student=user).count()
    total_spent = Booking.objects.filter(
        student=user,
        status__in=['confirmed', 'completed']
    ).aggregate(total=Sum('final_amount'))['total'] or Decimal('0.00')
    
    # Create deletion log with actual model fields
    AccountDeletionLog.objects.create(
        user_email=user.email,
        user_name=f"{user.first_name} {user.last_name}".strip() or user.username,
        user_role='student',
        reason=reason,
        other_reason=other_reason,
        user_joined_date=user.created_at,
        total_sessions=total_sessions,
        total_spent=total_spent
    )
    
    # Deactivate user account
    user.is_active = False
    user.save()
    
    messages.success(request, 'Your account has been deleted successfully.')
    return redirect('main:home')

# Password Reset Request View
def password_reset_request(request):
    if request.user.is_authenticated:
        return redirect('main:home')
    
    if request.method == 'POST':
        email = request.POST.get('email', '').strip()
        
        if not email:
            messages.error(request, 'Please enter your email address.')
            return render(request, 'users/password_reset_request.html')
        
        try:
            user = Account.objects.get(email=email)
            
            # Generate password reset token
            token = default_token_generator.make_token(user)
            uid = urlsafe_base64_encode(force_bytes(user.pk))
            
            # Build reset URL
            reset_url = request.build_absolute_uri(
                reverse('users:password_reset_confirm', kwargs={'uidb64': uid, 'token': token})
            )
            
            # Send password reset email
            try:
                context = {
                    'user': user,
                    'reset_url': reset_url,
                    'current_year': timezone.now().year,
                }
                
                html_content = render_to_string('emails/password_reset_email.html', context)
                text_content = strip_tags(html_content)
                
                subject = 'Reset Your Levchary Password'
                from_email = settings.EMAIL_HOST_USER
                
                email_message = EmailMultiAlternatives(
                    subject=subject,
                    body=text_content,
                    from_email=from_email,
                    to=[user.email],
                    reply_to=[from_email]
                )
                
                email_message.attach_alternative(html_content, "text/html")
                email_message.send(fail_silently=False)
                
                logger.info(f"Password reset email sent successfully to {user.email}")
                
            except Exception as e:
                logger.error(f"Error sending password reset email to {user.email}: {str(e)}")
                messages.error(request, 'Failed to send password reset email. Please try again later.')
                return render(request, 'users/password_reset_request.html')
            
            messages.success(request, 'Password reset instructions have been sent to your email.')
            return redirect('users:password_reset_done')
            
        except Account.DoesNotExist:
            # Don't reveal that the email doesn't exist (security best practice)
            messages.success(request, 'If an account exists with this email, password reset instructions have been sent.')
            return redirect('users:password_reset_done')
    
    return render(request, 'users/password_reset_request.html')


# Password Reset Done View
def password_reset_done(request):
    return render(request, 'users/password_reset_done.html')


# Password Reset Confirm View
def password_reset_confirm(request, uidb64, token):
    try:
        uid = force_str(urlsafe_base64_decode(uidb64))
        user = Account.objects.get(pk=uid)
    except (TypeError, ValueError, OverflowError, Account.DoesNotExist):
        user = None
    
    if user is not None and default_token_generator.check_token(user, token):
        if request.method == 'POST':
            password1 = request.POST.get('password1')
            password2 = request.POST.get('password2')
            
            errors = {}
            
            if not password1 or not password2:
                errors['password'] = 'Both password fields are required.'
            elif password1 != password2:
                errors['password2'] = 'Passwords do not match.'
            elif len(password1) < 8:
                errors['password1'] = 'Password must be at least 8 characters long.'
            
            if errors:
                for field, error in errors.items():
                    messages.error(request, error)
                return render(request, 'users/password_reset_confirm.html', {
                    'validlink': True,
                    'uidb64': uidb64,
                    'token': token
                })
            
            # Set the new password
            user.set_password(password1)
            user.save()
            
            # Update session to prevent logout
            update_session_auth_hash(request, user)
            
            logger.info(f"Password reset successful for user {user.email}")
            
            messages.success(request, 'Your password has been reset successfully! You can now log in with your new password.')
            return redirect('users:password_reset_complete')
        
        return render(request, 'users/password_reset_confirm.html', {
            'validlink': True,
            'uidb64': uidb64,
            'token': token
        })
    else:
        messages.error(request, 'The password reset link is invalid or has expired.')
        return render(request, 'users/password_reset_confirm.html', {'validlink': False})


# Password Reset Complete View
def password_reset_complete(request):
    return render(request, 'users/password_reset_complete.html')


# Change Password View (for logged-in users)
@login_required
def change_password(request):
    if request.method == 'POST':
        current_password = request.POST.get('current_password')
        new_password1 = request.POST.get('new_password1')
        new_password2 = request.POST.get('new_password2')
        
        errors = {}
        
        # Validate current password
        if not request.user.check_password(current_password):
            errors['current_password'] = 'Current password is incorrect.'
        
        # Validate new passwords
        if not new_password1 or not new_password2:
            errors['password'] = 'Both new password fields are required.'
        elif new_password1 != new_password2:
            errors['password2'] = 'New passwords do not match.'
        elif len(new_password1) < 8:
            errors['password1'] = 'Password must be at least 8 characters long.'
        elif current_password == new_password1:
            errors['password1'] = 'New password must be different from current password.'
        
        if errors:
            for field, error in errors.items():
                messages.error(request, error)
            return render(request, 'users/change_password.html')
        
        # Change password
        request.user.set_password(new_password1)
        request.user.save()
        
        # Update session to prevent logout
        update_session_auth_hash(request, request.user)
        
        logger.info(f"Password changed successfully for user {request.user.email}")
        
        messages.success(request, 'Your password has been changed successfully!')
        return redirect('users:profile')
    
    return render(request, 'users/change_password.html')
