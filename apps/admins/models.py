from django.db import models
from django.core.validators import MinValueValidator, MaxValueValidator
from django.utils import timezone
from apps.users.models import Account
from decimal import Decimal
from datetime import timedelta


class Subject(models.Model):
    name = models.CharField(max_length=200, unique=True)
    description = models.TextField(blank=True)
    
    online_hourly_student_fee = models.DecimalField(
        max_digits=10, 
        decimal_places=2, 
        help_text="Hourly student fee for online sessions",
        null=True
    )
    online_hourly_instructor_fee = models.DecimalField(
        max_digits=10, 
        decimal_places=2, 
        help_text="Hourly instructor earnings for online sessions",
        null=True
    )
    
    in_person_hourly_student_fee = models.DecimalField(
        max_digits=10, 
        decimal_places=2, 
        help_text="Hourly student fee for in-person sessions",
        null=True
    )
    in_person_hourly_instructor_fee = models.DecimalField(
        max_digits=10, 
        decimal_places=2, 
        help_text="Hourly instructor earnings for in-person sessions",
        null=True
    )
    
    group_discount_per_student = models.DecimalField(
        max_digits=5, 
        decimal_places=2, 
        default=0, 
        validators=[MinValueValidator(0), MaxValueValidator(100)], 
        help_text="Discount percentage per additional student"
    )
    max_group_discount = models.DecimalField(
        max_digits=5, 
        decimal_places=2, 
        default=0, 
        validators=[MinValueValidator(0), MaxValueValidator(100)], 
        help_text="Maximum total discount percentage cap"
    )
    
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(Account, on_delete=models.SET_NULL, null=True, blank=True, related_name='created_subjects')
    
    class Meta:
        db_table = 'subjects'
        ordering = ['name']
    
    def __str__(self):
        return self.name
    
    def get_student_hourly_fee(self, session_type):
        if session_type == 'online':
            return self.online_hourly_student_fee
        elif session_type == 'in_person':
            return self.in_person_hourly_student_fee
        return Decimal('0.00')
    
    def get_instructor_hourly_fee(self, session_type):
        if session_type == 'online':
            return self.online_hourly_instructor_fee
        elif session_type == 'in_person':
            return self.in_person_hourly_instructor_fee
        return Decimal('0.00')
    
    def calculate_group_discount(self, num_students):
        if num_students <= 1:
            return Decimal('0.00')
        
        additional_students = num_students - 1
        calculated_discount = self.group_discount_per_student * additional_students
        
        if self.max_group_discount > 0:
            return min(calculated_discount, self.max_group_discount)
        
        return calculated_discount
    
    def calculate_session_price(self, session_type, duration_hours, num_students=1):
        hourly_rate = self.get_student_hourly_fee(session_type)
        base_price = hourly_rate * Decimal(str(duration_hours))
        
        total_before_discount = base_price * num_students
        
        discount_percentage = self.calculate_group_discount(num_students)
        discount_amount = (total_before_discount * discount_percentage) / Decimal('100')
        
        final_price = total_before_discount - discount_amount
        return final_price
    
    def get_platform_commission(self, session_type, duration_hours, num_students=1):
        student_total = self.calculate_session_price(session_type, duration_hours, num_students)
        
        instructor_hourly = self.get_instructor_hourly_fee(session_type)
        instructor_base = instructor_hourly * Decimal(str(duration_hours)) * num_students
        
        discount_percentage = self.calculate_group_discount(num_students)
        instructor_discount = (instructor_base * discount_percentage) / Decimal('100')
        instructor_total = instructor_base - instructor_discount
        
        commission = student_total - instructor_total
        return commission
    
    def get_student_fee(self, session_type):
        if session_type == 'online':
            return self.online_hourly_student_fee or Decimal('0.00')
        elif session_type == 'in_person':
            return self.in_person_hourly_student_fee or Decimal('0.00')
        return Decimal('0.00')

    def get_instructor_fee(self, session_type):
        if session_type == 'online':
            return self.online_hourly_instructor_fee or Decimal('0.00')
        elif session_type == 'in_person':
            return self.in_person_hourly_instructor_fee or Decimal('0.00')
        return Decimal('0.00')


class DiscountCoupon(models.Model):
    DISCOUNT_TYPE_CHOICES = [
        ('percentage', 'Percentage'),
        ('fixed', 'Fixed Amount'),
    ]
    
    code = models.CharField(max_length=50, unique=True)
    discount_type = models.CharField(max_length=20, choices=DISCOUNT_TYPE_CHOICES, default='percentage')
    discount_value = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0)], help_text="Percentage (0-100) or fixed amount")
    max_uses = models.IntegerField(null=True, blank=True, help_text="Leave blank for unlimited uses")
    used_count = models.IntegerField(default=0)
    valid_from = models.DateTimeField()
    valid_until = models.DateTimeField()
    min_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0, help_text="Minimum booking amount required")
    is_active = models.BooleanField(default=True)
    instructors = models.ManyToManyField(Account, blank=True, related_name='coupons', limit_choices_to={'role': 'instructor'})
    created_by = models.ForeignKey(Account, on_delete=models.SET_NULL, null=True, related_name='created_coupons')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'discount_coupons'
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.code} - {self.discount_value}{'%' if self.discount_type == 'percentage' else '$'}"
    
    def is_valid(self, instructor=None):
        now = timezone.now()
        
        if not self.is_active:
            return False, "Coupon is inactive"
        if now < self.valid_from:
            return False, "Coupon is not yet valid"
        if now > self.valid_until:
            return False, "Coupon has expired"
        if self.max_uses and self.used_count >= self.max_uses:
            return False, "Coupon has reached maximum uses"
        if instructor and self.instructors.exists():
            if not self.instructors.filter(id=instructor.id).exists():
                return False, "Coupon not valid for this instructor"
        
        return True, "Valid"
    
    def calculate_discount(self, amount):
        if self.discount_type == 'percentage':
            percentage = min(self.discount_value, Decimal('100.00'))
            return (amount * percentage) / Decimal('100.00')
        else:
            return min(self.discount_value, amount)
    
    def apply_discount(self, amount, instructor=None):
        if amount < self.min_amount:
            return amount, Decimal('0.00'), f"Minimum amount ${self.min_amount} required"
        
        is_valid, message = self.is_valid(instructor)
        if not is_valid:
            return amount, Decimal('0.00'), message
        
        discount = self.calculate_discount(amount)
        final_amount = max(amount - discount, Decimal('0.00'))
        return final_amount, discount, "Discount applied successfully"


class SystemNotification(models.Model):
    TARGET_CHOICES = [
        ('all', 'All Users'),
        ('students', 'All Students'),
        ('instructors', 'All Instructors'),
        ('parents', 'All Parents'),
    ]
    
    PRIORITY_CHOICES = [
        ('low', 'Low'),
        ('medium', 'Medium'),
        ('high', 'High'),
    ]
    
    title = models.CharField(max_length=255)
    message = models.TextField()
    target_group = models.CharField(max_length=20, choices=TARGET_CHOICES)
    priority = models.CharField(max_length=10, choices=PRIORITY_CHOICES, default='medium')
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(Account, on_delete=models.SET_NULL, null=True, related_name='created_notifications')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'system_notifications'
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.title} - {self.get_target_group_display()}"


class PlatformSettings(models.Model):
    minimum_payout_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('50.00'), help_text="Minimum amount required for payout requests")
    max_students_per_booking = models.IntegerField(default=10, validators=[MinValueValidator(1)], help_text="Maximum number of students allowed per booking")
    booking_cancellation_hours = models.IntegerField(default=24, help_text="Minimum hours before session to allow cancellation")
    session_approval_required = models.BooleanField(default=True, help_text="Require admin approval for new sessions")
    instructor_approval_required = models.BooleanField(default=True, help_text="Require admin approval for new instructors")
    allow_group_bookings = models.BooleanField(default=True, help_text="Allow students to book for multiple people")
    site_maintenance_mode = models.BooleanField(default=False, help_text="Enable maintenance mode")
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(Account, on_delete=models.SET_NULL, null=True, blank=True, related_name='platform_settings_updates')
    
    class Meta:
        db_table = 'platform_settings'
        verbose_name = 'Platform Settings'
        verbose_name_plural = 'Platform Settings'
    
    def __str__(self):
        return f"Platform Settings (Updated: {self.updated_at.strftime('%Y-%m-%d %H:%M')})"
    
    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)
    
    @classmethod
    def get_settings(cls):
        settings, created = cls.objects.get_or_create(pk=1)
        return settings

class Announcement(models.Model):
    TARGET_CHOICES = [
        ('all', 'All (Public)'),
        ('students', 'Students Only'),
        ('instructors', 'Instructors Only'),
    ]
    
    PRIORITY_CHOICES = [
        ('low', 'Low'),
        ('medium', 'Medium'),
        ('high', 'High'),
    ]
    
    title = models.CharField(max_length=255)
    content = models.TextField()
    target_audience = models.CharField(max_length=20, choices=TARGET_CHOICES, default='all')
    priority = models.CharField(max_length=20, choices=PRIORITY_CHOICES, default='medium')
    send_email = models.BooleanField(default=False, help_text="Send email notification to target audience")
    email_sent = models.BooleanField(default=False)
    email_sent_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(Account, on_delete=models.SET_NULL, null=True, related_name='created_announcements')
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    
    class Meta:
        db_table = 'announcements'
        ordering = ['-created_at']
    
    def save(self, *args, **kwargs):
        if not self.expires_at:
            self.expires_at = timezone.now() + timedelta(days=30)
        super().save(*args, **kwargs)
    
    def is_expired(self):
        return timezone.now() > self.expires_at
    
    def __str__(self):
        return f"{self.title} - {self.get_target_audience_display()}"


class AnnouncementRead(models.Model):
    announcement = models.ForeignKey(Announcement, on_delete=models.CASCADE, related_name='reads')
    user = models.ForeignKey(Account, on_delete=models.CASCADE, related_name='read_announcements')
    read_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        db_table = 'announcement_reads'
        unique_together = ['announcement', 'user']
    
    def __str__(self):
        return f"{self.user.get_full_name()} read {self.announcement.title}"
