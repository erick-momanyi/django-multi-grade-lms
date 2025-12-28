from django.db import models
from django.contrib.auth.models import AbstractBaseUser
from .managers import MyAccountManager
import hashlib
import uuid
from django.utils import timezone

class Account(AbstractBaseUser):
    ROLE_CHOICES = [
        ('student', 'Student'),
        ('instructor', 'Instructor'),
        ('parent', 'Parent/Guardian'),
        ('admin', 'Administrator'),
    ]
    
    GENDER_CHOICES = (
        (1, 'Male'),
        (2, 'Female'),
        (3, 'Other'),
        (4, '...')
    )
    
    first_name = models.CharField(max_length=50, null=True)
    last_name = models.CharField(max_length=50, null=True)
    other_names = models.CharField(max_length=100, null=True, blank=True)
    email = models.EmailField(verbose_name='email', max_length=60, unique=True)
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='student')
    gender = models.IntegerField(choices=GENDER_CHOICES, default=4)
    phone = models.CharField(max_length=15, null=True, blank=True)
    date_of_birth = models.DateField(blank=True, null=True)
    profile_picture = models.ImageField(upload_to='profiles/', blank=True, null=True)
    location = models.CharField(max_length=255, null=True, blank=True)
    bio = models.TextField(null=True, blank=True)
    details = models.TextField(null=True, blank=True)
    
    # Security
    two_factor_enabled = models.BooleanField(default=False)
    
    # Notification Preferences
    email_session_reminders = models.BooleanField(default=True)
    email_payment_updates = models.BooleanField(default=True)
    email_new_messages = models.BooleanField(default=True)
    email_promotions = models.BooleanField(default=False)
    sms_session_reminders = models.BooleanField(default=False)
    sms_urgent_updates = models.BooleanField(default=False)
    
    is_subscribed = models.BooleanField(default=False)
    is_verified = models.BooleanField(default=False)
    is_admin = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    is_superuser = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    USERNAME_FIELD = 'email'

    objects = MyAccountManager()

    def __str__(self):
        return self.email

    def has_perm(self, perm, obj=None):
        return self.is_admin

    def has_module_perms(self, app_label):
        return True
    
    @property
    def get_short_name(self):
        if self.first_name:
            return self.first_name.title()
        return self.email.split('@')[0]

    @property
    def get_full_name(self):
        full_name = ''
        if self.first_name:
            full_name += f"{self.first_name.title()} "
        if self.other_names:
            for name in self.other_names.split():
                full_name += f"{name[0].upper()}."
            full_name += ' '
        if self.last_name:
            full_name += f"{self.last_name.title()}"
        full_name = full_name.strip()
        if not full_name:
            full_name = self.email.split('@')[0]
        return full_name

    @property
    def get_avatar(self):
        import random
        if self.profile_picture:
            return self.profile_picture.url
        email = self.email
        email_hash = hashlib.md5(email.encode()).hexdigest()
        root_url = 'https://www.gravatar.com/avatar/'
        default = 'https://api.dicebear.com/9.x/initials/png?seed='+self.get_full_name+'&backgroundType=gradientLinear'
        avatar = f"{root_url}{email_hash}?d={default}"
        return default
    
    @property
    def get_gender_display_text(self):
        gender_map = {
            1: 'Male',
            2: 'Female',
            3: 'Other',
            4: 'Prefer not to say'
        }
        return gender_map.get(self.gender, 'Not specified')


class Favorite(models.Model):
    student = models.ForeignKey(Account, on_delete=models.CASCADE, related_name='favorites')
    instructor = models.ForeignKey(Account, on_delete=models.CASCADE, related_name='favorited_by')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('student', 'instructor')
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.student.get_full_name} -> {self.instructor.get_full_name}"

class AccountDeletionLog(models.Model):
    REASON_CHOICES = [
        ('no_longer_using', 'No longer using the service'),
        ('privacy_concerns', 'Privacy concerns'),
        ('too_many_notifications', 'Too many notifications/emails'),
        ('poor_experience', 'Poor user experience'),
        ('other', 'Other'),
    ]
    
    user_email = models.EmailField()
    user_name = models.CharField(max_length=255)
    user_role = models.CharField(max_length=20)
    reason = models.CharField(max_length=50, choices=REASON_CHOICES)
    other_reason = models.TextField(blank=True, null=True)
    deleted_at = models.DateTimeField(auto_now_add=True)
    user_joined_date = models.DateTimeField(null=True, blank=True)
    total_sessions = models.IntegerField(default=0)
    total_spent = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    
    class Meta:
        ordering = ['-deleted_at']
        verbose_name = 'Account Deletion Log'
        verbose_name_plural = 'Account Deletion Logs'
    
    def __str__(self):
        return f"{self.user_email} - {self.get_reason_display()}"
    
    @property
    def account_age_days(self):
        """Calculate how long the account existed"""
        if self.user_joined_date:
            delta = self.deleted_at - self.user_joined_date
            return delta.days
        return 0

class SupportTicket(models.Model):
    CATEGORY_CHOICES = [
        ('technical', 'Technical Issues'),
        ('payment', 'Payment Issues'),
        ('session', 'Session Issues'),
        ('account', 'Account Issues'),
        ('other', 'Other'),
    ]
    
    PRIORITY_CHOICES = [
        ('low', 'Low'),
        ('medium', 'Medium'),
        ('high', 'High'),
    ]
    
    STATUS_CHOICES = [
        ('opened', 'Opened'),
        ('inprogress', 'In Progress'),
        ('closed', 'Closed'),
    ]
    
    ticket_id = models.CharField(max_length=20, unique=True, editable=False, db_index=True)
    user = models.ForeignKey(Account, on_delete=models.CASCADE, related_name='support_tickets')
    subject = models.CharField(max_length=255)
    description = models.TextField()
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES)
    priority = models.CharField(max_length=10, choices=PRIORITY_CHOICES, default='medium')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='opened', db_index=True)
    attachment = models.FileField(
        upload_to='support_tickets/attachments/%Y/%m/', 
        null=True, 
        blank=True,
        help_text='Accepted formats: JPG, PNG, PDF, DOC, DOCX, TXT (Max 5MB)'
    )
    admin_response = models.TextField(null=True, blank=True)
    responded_by = models.ForeignKey(
        Account, 
        on_delete=models.SET_NULL, 
        null=True, 
        blank=True, 
        related_name='ticket_responses',
        limit_choices_to={'role__in': ['admin', 'staff']}
    )
    responded_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Support Ticket'
        verbose_name_plural = 'Support Tickets'
        indexes = [
            models.Index(fields=['-created_at', 'status']),
            models.Index(fields=['user', 'status']),
        ]
    
    def __str__(self):
        return f"{self.ticket_id} - {self.subject}"
    
    def save(self, *args, **kwargs):
        if not self.ticket_id:
            # Generate unique ticket ID
            self.ticket_id = self._generate_ticket_id()
        
        # Set responded_at timestamp when admin_response is added
        if self.admin_response and not self.responded_at:
            self.responded_at = timezone.now()
        
        super().save(*args, **kwargs)
    
    def _generate_ticket_id(self):
        """Generate a unique ticket ID"""
        while True:
            ticket_id = f"TKT{uuid.uuid4().hex[:8].upper()}"
            if not SupportTicket.objects.filter(ticket_id=ticket_id).exists():
                return ticket_id
    
    @property
    def is_open(self):
        """Check if ticket is still open"""
        return self.status in ['opened', 'inprogress']
    
    @property
    def is_closed(self):
        """Check if ticket is closed"""
        return self.status == 'closed'
    
    @property
    def has_response(self):
        """Check if admin has responded"""
        return bool(self.admin_response)
    
    @property
    def priority_color(self):
        """Get color code for priority"""
        colors = {
            'low': 'success',
            'medium': 'primary',
            'high': 'danger'
        }
        return colors.get(self.priority, 'secondary')
    
    @property
    def status_color(self):
        """Get color code for status"""
        colors = {
            'opened': 'purple',
            'inprogress': 'warning',
            'closed': 'success'
        }
        return colors.get(self.status, 'secondary')
    
    def close_ticket(self, admin_user=None):
        """Close the ticket"""
        self.status = 'closed'
        if admin_user:
            self.responded_by = admin_user
        self.save()
    
    def reopen_ticket(self):
        """Reopen a closed ticket"""
        if self.status == 'closed':
            self.status = 'opened'
            self.save()