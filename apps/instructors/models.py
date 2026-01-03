from django.db import models
from django.core.validators import MinValueValidator, MaxValueValidator
from django.utils import timezone
from apps.users.models import Account
from decimal import Decimal
import uuid
from django.db.models import Avg, Sum, Count, Q


class PlatformSettings(models.Model):
    platform_fee_per_student = models.DecimalField(
        max_digits=10, 
        decimal_places=2, 
        default=Decimal('2.50'),
        help_text="Platform fee charged per student in each booking"
    )
    instructor_share_percentage = models.DecimalField(
        max_digits=5, 
        decimal_places=2, 
        default=Decimal('60.00'),
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        help_text="Percentage of revenue (after platform fees) that instructors receive"
    )
    minimum_payout_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal('50.00'),
        help_text="Minimum amount required for payout requests"
    )
    tax_percentage = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        help_text="Tax percentage applied to bookings"
    )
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
    
    @classmethod
    def get_platform_fee_per_student(cls):
        return cls.get_settings().platform_fee_per_student
    
    @classmethod
    def get_instructor_share_percentage(cls):
        return cls.get_settings().instructor_share_percentage
    
    @classmethod
    def get_minimum_payout_amount(cls):
        return cls.get_settings().minimum_payout_amount
    
    @classmethod
    def get_tax_percentage(cls):
        return cls.get_settings().tax_percentage


class InstructorProfile(models.Model):
    user = models.OneToOneField(Account, on_delete=models.CASCADE, related_name='instructor_profile')
    bio = models.TextField(blank=True)
    specialization = models.CharField(max_length=255, blank=True, help_text="Primary area of expertise") 
    subjects = models.CharField(max_length=255, help_text="Comma-separated list of subjects")
    hourly_rate = models.DecimalField(max_digits=10, decimal_places=2)
    is_approved = models.BooleanField(default=False)    
    experience_years = models.IntegerField(default=0, validators=[MinValueValidator(0)])
    education = models.TextField(blank=True)
    certifications = models.TextField(blank=True)
    languages = models.CharField(max_length=255, blank=True, help_text="Comma-separated list of languages")
    availability = models.TextField(blank=True, help_text="General availability description")
    rating = models.DecimalField(max_digits=3, decimal_places=2, default=0.00, validators=[MinValueValidator(0), MaxValueValidator(5)])
    total_reviews = models.IntegerField(default=0)
    total_sessions = models.IntegerField(default=0)
    stripe_account_id = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'instructor_profiles'
        ordering = ['-rating', '-total_sessions']
    
    def __str__(self):
        return f"{self.user.get_full_name} - Instructor"
    
    def get_subjects_list(self):
        return [s.strip() for s in self.subjects.split(',') if s.strip()]
    
    def get_languages_list(self):
        if not self.languages:
            return []
        return [l.strip() for l in self.languages.split(',') if l.strip()]
    
    def update_rating(self):
        reviews = self.user.received_reviews.filter(is_approved=True)
        if reviews.exists():
            self.rating = reviews.aggregate(models.Avg('rating'))['rating__avg']
            self.total_reviews = reviews.count()
            self.save()
    
    def get_total_earnings(self):
        total = Booking.objects.filter(
            session__instructor=self.user,
            payment_status='completed',
            status='completed'
        ).aggregate(total=Sum('final_amount'))['total'] or Decimal('0.00')
        return total
    
    def get_instructor_earnings(self):
        settings = PlatformSettings.get_settings()
        bookings = Booking.objects.filter(
            session__instructor=self.user,
            payment_status='completed',
            status='completed'
        )
        
        total_earnings = Decimal('0.00')
        for booking in bookings:
            revenue_after_platform_fee = booking.final_amount - booking.platform_fee - booking.tax_amount
            instructor_share = revenue_after_platform_fee * (settings.instructor_share_percentage / Decimal('100.00'))
            total_earnings += instructor_share
        
        return total_earnings
    
    def get_platform_fees(self):
        total = Booking.objects.filter(
            session__instructor=self.user,
            payment_status='completed',
            status='completed'
        ).aggregate(total=Sum('platform_fee'))['total'] or Decimal('0.00')
        return total
    
    def get_available_balance(self):
        total_earnings = self.get_instructor_earnings()
        paid_out = PayoutRequest.objects.filter(
            instructor=self.user,
            status='completed'
        ).aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
        return total_earnings - paid_out
    
    def get_total_students_taught(self):
        return Booking.objects.filter(
            session__instructor=self.user,
            status='completed'
        ).aggregate(total=Sum('num_students'))['total'] or 0
    
    def get_unique_students_count(self):
        return Booking.objects.filter(
            session__instructor=self.user,
            status='completed'
        ).values('student').distinct().count()
    
    def get_completed_bookings_count(self):
        return Booking.objects.filter(
            session__instructor=self.user,
            status='completed'
        ).count()
    
    def get_active_sessions_count(self):
        return Session.objects.filter(
            instructor=self.user,
            status='active'
        ).count()
    
    def get_monthly_earnings(self, year=None):
        if year is None:
            year = timezone.now().year
        
        from django.db.models.functions import TruncMonth
        
        settings = PlatformSettings.get_settings()
        
        monthly_data = Booking.objects.filter(
            session__instructor=self.user,
            payment_status='completed',
            status='completed',
            scheduled_date__year=year
        ).annotate(
            month=TruncMonth('scheduled_date')
        ).values('month').annotate(
            total_amount=Sum('final_amount'),
            total_platform_fee=Sum('platform_fee'),
            total_tax=Sum('tax_amount'),
            total_students=Sum('num_students')
        ).order_by('month')
        
        result = []
        for item in monthly_data:
            total = item['total_amount'] or Decimal('0.00')
            platform_fees = item['total_platform_fee'] or Decimal('0.00')
            tax = item['total_tax'] or Decimal('0.00')
            revenue_after_fees = total - platform_fees - tax
            instructor_share = revenue_after_fees * (settings.instructor_share_percentage / Decimal('100.00'))
            
            result.append({
                'month': item['month'],
                'earnings': instructor_share,
                'students': item['total_students'] or 0
            })
        
        return result
    
    def get_total_bookings(self):
        return Booking.objects.filter(
            session__instructor=self.user
        ).count()
        
    def has_stripe_connected(self):
        return bool(self.stripe_account_id and self.stripe_account_id.strip())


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


class Session(models.Model):
    STATUS_CHOICES = [
        ('active', 'Active'),
        ('inactive', 'Inactive'),
        ('pending', 'Pending Approval'),
    ]
    
    instructor = models.ForeignKey(Account, on_delete=models.CASCADE, related_name='instructor_sessions', limit_choices_to={'role': 'instructor'})
    subject = models.CharField(max_length=200)
    description = models.TextField()
    cover_image = models.ImageField(upload_to='sessions/covers/%Y/%m/', blank=True, null=True, help_text="Session cover image (recommended: 800x400px)")
    duration = models.IntegerField(help_text="Duration in minutes")
    base_price = models.DecimalField(max_digits=10, decimal_places=2, help_text="Base price per student")
    group_discount_per_student = models.DecimalField(max_digits=5, decimal_places=2, default=0, validators=[MinValueValidator(0), MaxValueValidator(100)], help_text="Discount percentage per additional student (e.g., 5% off per student)")
    max_group_discount = models.DecimalField(max_digits=5, decimal_places=2, default=0, validators=[MinValueValidator(0), MaxValueValidator(100)], help_text="Maximum total discount percentage cap (e.g., max 25% off total)")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'sessions'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['instructor', 'status']),
        ]
    
    def __str__(self):
        return f"{self.subject} - {self.instructor.get_full_name}"
    
    def get_cover_image(self):
        if self.cover_image:
            return self.cover_image.url
        return None
    
    def calculate_group_discount(self, num_students):
        if num_students <= 1:
            return Decimal('0.00')
        
        additional_students = num_students - 1
        calculated_discount = self.group_discount_per_student * additional_students
        
        if self.max_group_discount > 0:
            return min(calculated_discount, self.max_group_discount)
        
        return calculated_discount
    
    def get_price_for_group(self, num_students):
        if num_students < 1:
            num_students = 1
        
        base_total = self.base_price * num_students
        
        if self.group_discount_per_student > 0 and num_students > 1:
            additional_students = num_students - 1
            discount_percentage = min(self.group_discount_per_student * additional_students, self.max_group_discount)
            discount_amount = (base_total * discount_percentage) / Decimal('100.00')
            total_price = base_total - discount_amount
            price_per_student = total_price / num_students
        else:
            discount_percentage = Decimal('0.00')
            discount_amount = Decimal('0.00')
            total_price = base_total
            price_per_student = self.base_price
        
        return total_price, discount_percentage, discount_amount, price_per_student
    
    def can_book(self):
        if self.status != 'active':
            return False, "Session is not available for booking"
        return True, "Available"
    
    def get_duration_hours(self):
        return self.duration / 60
    
    def get_total_students_booked(self):
        return self.bookings.filter(status='completed').aggregate(total=Sum('num_students'))['total'] or 0
    
    def get_total_earnings(self):
        return self.bookings.filter(
            payment_status='completed',
            status='completed'
        ).aggregate(total=Sum('final_amount'))['total'] or Decimal('0.00')
    
    def get_bookings_count(self):
        return self.bookings.filter(status='completed').count()


class Booking(models.Model):
    PAYMENT_STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('processing', 'Processing'),
        ('completed', 'Completed'),
        ('failed', 'Failed'),
        ('refunded', 'Refunded'),
    ]
    
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('confirmed', 'Confirmed'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled'),
    ]
    
    booking_id = models.CharField(max_length=50, unique=True, editable=False)
    student = models.ForeignKey(Account, on_delete=models.CASCADE, related_name='student_bookings', help_text="Primary student who made the booking")
    session = models.ForeignKey(Session, on_delete=models.CASCADE, related_name='bookings')
    num_students = models.IntegerField(default=1, validators=[MinValueValidator(1)], help_text="Total number of students in this booking")
    additional_students_info = models.JSONField(default=dict, blank=True, help_text="Information about additional students (names, emails, etc.)")
    
    student_first_name = models.CharField(max_length=100, null=True, blank=True)
    student_last_name = models.CharField(max_length=100, null=True, blank=True)
    student_email = models.EmailField(null=True, blank=True)
    student_phone = models.CharField(max_length=20, null=True, blank=True)
    
    scheduled_date = models.DateField()
    scheduled_time = models.TimeField()
    end_time = models.TimeField()
    
    base_price = models.DecimalField(max_digits=10, decimal_places=2, help_text="Base price per student")
    base_total = models.DecimalField(max_digits=10, decimal_places=2, default=0, help_text="Base price × number of students")
    group_discount_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=0, help_text="Applied group discount percentage")
    group_discount_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0, help_text="Total group discount amount")
    subtotal_after_group_discount = models.DecimalField(max_digits=10, decimal_places=2, default=0, help_text="Amount after group discount, before coupon")
    
    coupon = models.ForeignKey(DiscountCoupon, on_delete=models.SET_NULL, null=True, blank=True)
    coupon_discount = models.DecimalField(max_digits=10, decimal_places=2, default=0, help_text="Discount from coupon code")
    
    platform_fee = models.DecimalField(max_digits=10, decimal_places=2, default=0, help_text="Platform service fee (per student)")
    tax_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0, help_text="Tax amount")
    final_amount = models.DecimalField(max_digits=10, decimal_places=2, help_text="Total amount paid by student")
    
    payment_status = models.CharField(max_length=20, choices=PAYMENT_STATUS_CHOICES, default='pending')
    payment_method = models.CharField(max_length=50, blank=True)
    stripe_payment_intent_id = models.CharField(max_length=255, blank=True)
    stripe_charge_id = models.CharField(max_length=255, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    
    meeting_link = models.URLField(blank=True)
    meeting_password = models.CharField(max_length=100, blank=True)
    notes = models.TextField(blank=True, help_text="Student's notes or special requests")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancellation_reason = models.TextField(blank=True)
    cancelled_by = models.ForeignKey(Account, on_delete=models.SET_NULL, null=True, blank=True, related_name='cancelled_bookings')
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'bookings'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['student', 'status']),
            models.Index(fields=['session', 'status']),
            models.Index(fields=['booking_id']),
            models.Index(fields=['scheduled_date', 'scheduled_time']),
        ]
    
    def __str__(self):
        group_info = f" ({self.num_students} students)" if self.num_students > 1 else ""
        return f"{self.booking_id} - {self.student.get_full_name} with {self.session.instructor.get_full_name}{group_info}"
        
    def save(self, *args, **kwargs):
        if not self.booking_id:
            self.booking_id = f"BK{uuid.uuid4().hex[:8].upper()}"
        
        if not self.base_price:
            self.base_price = self.session.base_price
        
        if not self.base_total:
            self.base_total = self.base_price * self.num_students
        
        if self.scheduled_time and not self.end_time:
            from datetime import datetime, timedelta
            start_datetime = datetime.combine(self.scheduled_date, self.scheduled_time)
            end_datetime = start_datetime + timedelta(minutes=self.session.duration)
            self.end_time = end_datetime.time()
        
        super().save(*args, **kwargs)
    
    def is_group_booking(self):
        return self.num_students > 1
    
    def calculate_pricing(self):
        settings = PlatformSettings.get_settings()
        
        self.base_price = self.session.base_price
        self.base_total = self.base_price * self.num_students
        
        total_price, discount_pct, discount_amt, price_per_student = self.session.get_price_for_group(self.num_students)
        
        self.group_discount_percentage = discount_pct
        self.group_discount_amount = discount_amt
        self.subtotal_after_group_discount = total_price
        
        if self.coupon:
            _, coupon_discount, _ = self.coupon.apply_discount(self.subtotal_after_group_discount, self.session.instructor)
            self.coupon_discount = coupon_discount
        else:
            self.coupon_discount = Decimal('0.00')
        
        amount_after_discounts = self.subtotal_after_group_discount - self.coupon_discount
        
        self.platform_fee = settings.platform_fee_per_student * self.num_students
        self.tax_amount = amount_after_discounts * (settings.tax_percentage / Decimal('100.00'))
        self.final_amount = amount_after_discounts + self.platform_fee + self.tax_amount
        self.final_amount = max(self.final_amount, Decimal('0.00'))
        
        return self.final_amount
    
    def get_pricing_breakdown(self):
        return {
            'num_students': self.num_students,
            'base_price_per_student': self.base_price,
            'base_total': self.base_total,
            'group_discount_percentage': self.group_discount_percentage,
            'group_discount_amount': self.group_discount_amount,
            'subtotal_after_group_discount': self.subtotal_after_group_discount,
            'coupon_discount': self.coupon_discount,
            'platform_fee': self.platform_fee,
            'tax_amount': self.tax_amount,
            'final_amount': self.final_amount,
            'price_per_student': self.final_amount / self.num_students if self.num_students > 0 else self.final_amount,
            'total_savings': self.group_discount_amount + self.coupon_discount,
            'is_group': self.is_group_booking(),
        }
    
    def get_instructor_earnings(self):
        if self.payment_status != 'completed' or self.status != 'completed':
            return Decimal('0.00')
        
        settings = PlatformSettings.get_settings()
        revenue_after_fees = self.final_amount - self.platform_fee - self.tax_amount
        instructor_share = revenue_after_fees * (settings.instructor_share_percentage / Decimal('100.00'))
        return instructor_share
    
    def get_confirmed_instructor_earnings(self):
        if self.payment_status != 'completed' or self.status != 'confirmed':
            return Decimal('0.00')
        
        settings = PlatformSettings.get_settings()
        revenue_after_fees = self.final_amount - self.platform_fee - self.tax_amount
        instructor_share = revenue_after_fees * (settings.instructor_share_percentage / Decimal('100.00'))
        return instructor_share
    
    def get_platform_fees(self):
        return self.platform_fee
    
    def get_student_full_name(self):
        return f"{self.student_first_name} {self.student_last_name}"
    
    def can_cancel(self):
        if self.status in ['cancelled', 'completed']:
            return False, "Booking cannot be cancelled"
        
        from datetime import datetime, timedelta
        session_datetime = datetime.combine(self.scheduled_date, self.scheduled_time)
        
        if timezone.is_naive(session_datetime):
            session_datetime = timezone.make_aware(session_datetime)
        
        if timezone.now() > session_datetime - timedelta(hours=24):
            return False, "Cannot cancel within 24 hours of session"
        
        return True, "Can be cancelled"
    
    def cancel(self, cancelled_by, reason=""):
        can_cancel, message = self.can_cancel()
        if not can_cancel:
            return False, message
        
        self.status = 'cancelled'
        self.cancelled_at = timezone.now()
        self.cancelled_by = cancelled_by
        self.cancellation_reason = reason
        self.save()
        
        return True, "Booking cancelled successfully"
    
    def get_duration_display(self):
        hours = self.session.duration // 60
        minutes = self.session.duration % 60
        if hours > 0 and minutes > 0:
            return f"{hours}h {minutes}m"
        elif hours > 0:
            return f"{hours}h"
        else:
            return f"{minutes}m"


class Review(models.Model):
    booking = models.OneToOneField(Booking, on_delete=models.CASCADE, related_name='review')
    student = models.ForeignKey(Account, on_delete=models.CASCADE, related_name='given_reviews')
    instructor = models.ForeignKey(Account, on_delete=models.CASCADE, related_name='received_reviews')
    rating = models.IntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    comment = models.TextField()
    is_approved = models.BooleanField(default=True)
    is_flagged = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'reviews'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['instructor', 'is_approved']),
        ]
    
    def __str__(self):
        return f"Review by {self.student.get_full_name} for {self.instructor.get_full_name} - {self.rating}★"
    
    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if self.is_approved:
            self.instructor.instructor_profile.update_rating()


class Availability(models.Model):
    DAYS_OF_WEEK = [
        (0, 'Monday'),
        (1, 'Tuesday'),
        (2, 'Wednesday'),
        (3, 'Thursday'),
        (4, 'Friday'),
        (5, 'Saturday'),
        (6, 'Sunday'),
    ]
    
    instructor = models.ForeignKey(Account, on_delete=models.CASCADE, related_name='instructor_availability_slots', limit_choices_to={'role': 'instructor'})
    day_of_week = models.IntegerField(choices=DAYS_OF_WEEK)
    start_time = models.TimeField()
    end_time = models.TimeField()
    is_available = models.BooleanField(default=True)
    
    class Meta:
        db_table = 'instructor_availability'
        ordering = ['day_of_week', 'start_time']
        unique_together = ['instructor', 'day_of_week', 'start_time']
    
    def __str__(self):
        return f"{self.instructor.get_full_name} - {self.get_day_of_week_display()} {self.start_time}-{self.end_time}"
    
    def is_slot_available(self, date, time, duration_minutes, exclude_session=None):
        from datetime import datetime, timedelta
        
        requested_end_time = (datetime.combine(date, time) + timedelta(minutes=duration_minutes)).time()
        
        if time < self.start_time or requested_end_time > self.end_time:
            return False
        
        bookings_query = Booking.objects.filter(
            session__instructor=self.instructor,
            scheduled_date=date,
            status__in=['pending', 'confirmed'],
            scheduled_time__lt=requested_end_time,
            end_time__gt=time
        )
        
        if exclude_session:
            now = timezone.now()
            other_sessions = bookings_query.exclude(session=exclude_session)
            same_session = bookings_query.filter(session=exclude_session)
            
            started_same_session = []
            for booking in same_session:
                booking_datetime = datetime.combine(booking.scheduled_date, booking.scheduled_time)
                if timezone.is_naive(booking_datetime):
                    booking_datetime = timezone.make_aware(booking_datetime)
                if booking_datetime <= now:
                    started_same_session.append(booking.id)
            
            conflicting_bookings = other_sessions.exists() or same_session.filter(id__in=started_same_session).exists()
        else:
            conflicting_bookings = bookings_query.exists()
        
        return not conflicting_bookings


class PayoutRequest(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('processing', 'Processing'),
        ('completed', 'Completed'),
        ('rejected', 'Rejected'),
    ]
    
    instructor = models.ForeignKey(Account, on_delete=models.CASCADE, related_name='payout_requests', limit_choices_to={'role': 'instructor'})
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    stripe_transfer_id = models.CharField(max_length=255, blank=True)
    notes = models.TextField(blank=True)
    processed_at = models.DateTimeField(null=True, blank=True)
    processed_by = models.ForeignKey(Account, on_delete=models.SET_NULL, null=True, blank=True, related_name='processed_payouts')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'payout_requests'
        ordering = ['-created_at']
    
    def __str__(self):
        return f"Payout for {self.instructor.get_full_name} - ${self.amount}"


class Announcement(models.Model):
    STATUS_CHOICES = [
        ('published', 'Published'),
        ('draft', 'Draft'),
    ]
    
    instructor = models.ForeignKey(Account, on_delete=models.CASCADE, related_name='announcements', limit_choices_to={'role': 'instructor'})
    session = models.ForeignKey(Session, on_delete=models.CASCADE, related_name='announcements', null=True, blank=True, help_text="Leave blank for general announcements to all students")
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='draft')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'announcements'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['instructor', 'status']),
            models.Index(fields=['session', 'status']),
        ]
    
    def __str__(self):
        session_info = f" - {self.session.subject}" if self.session else " - All Sessions"
        return f"{self.title}{session_info}"
    
    def get_session_name(self):
        return self.session.subject if self.session else "All Sessions"
    
    def get_affected_students(self):
        if self.session:
            return Account.objects.filter(
                student_bookings__session=self.session,
                student_bookings__status__in=['confirmed', 'completed']
            ).distinct()
        else:
            return Account.objects.filter(
                student_bookings__session__instructor=self.instructor,
                student_bookings__status__in=['confirmed', 'completed']
            ).distinct()


class GradeScale(models.Model):
    instructor = models.ForeignKey(Account, on_delete=models.CASCADE, related_name='grade_scales', limit_choices_to={'role': 'instructor'})
    name = models.CharField(max_length=100, help_text="e.g., 'Default Grading Scale', 'Strict Scale'")
    is_default = models.BooleanField(default=False, help_text="Use this as default for new assignments")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'grade_scales'
        ordering = ['-is_default', 'name']
        indexes = [
            models.Index(fields=['instructor', 'is_default']),
        ]
    
    def __str__(self):
        default_text = " (Default)" if self.is_default else ""
        return f"{self.name}{default_text} - {self.instructor.get_full_name}"
    
    def save(self, *args, **kwargs):
        if self.is_default:
            GradeScale.objects.filter(instructor=self.instructor, is_default=True).exclude(pk=self.pk).update(is_default=False)
        super().save(*args, **kwargs)
    
    def get_grade_for_percentage(self, percentage):
        if percentage is None:
            return 'N/A'
        
        grade = self.grade_levels.filter(min_percentage__lte=percentage).order_by('-min_percentage').first()
        return grade.letter if grade else 'N/A'
    
    def get_grade_color(self, letter):
        grade = self.grade_levels.filter(letter=letter).first()
        return grade.color if grade else '#999999'


class GradeLevel(models.Model):
    grade_scale = models.ForeignKey(GradeScale, on_delete=models.CASCADE, related_name='grade_levels')
    letter = models.CharField(max_length=5, help_text="e.g., A, A+, B-, etc.")
    min_percentage = models.DecimalField(max_digits=5, decimal_places=2, validators=[MinValueValidator(0), MaxValueValidator(100)], help_text="Minimum percentage for this grade")
    max_percentage = models.DecimalField(max_digits=5, decimal_places=2, validators=[MinValueValidator(0), MaxValueValidator(100)], help_text="Maximum percentage for this grade")
    gpa_value = models.DecimalField(max_digits=3, decimal_places=2, validators=[MinValueValidator(0), MaxValueValidator(4)], help_text="GPA value (e.g., 4.0 for A)", null=True, blank=True)
    color = models.CharField(max_length=7, default='#4CAF50', help_text="Hex color code for display (e.g., #4CAF50)")
    description = models.CharField(max_length=100, blank=True, help_text="e.g., 'Excellent', 'Good', 'Pass'")
    
    class Meta:
        db_table = 'grade_levels'
        ordering = ['-min_percentage']
        unique_together = ['grade_scale', 'letter']
        indexes = [
            models.Index(fields=['grade_scale', 'min_percentage']),
        ]
    
    def __str__(self):
        return f"{self.letter} ({self.min_percentage}%-{self.max_percentage}%) - {self.grade_scale.name}"
    
    def clean(self):
        from django.core.exceptions import ValidationError
        if self.min_percentage > self.max_percentage:
            raise ValidationError('Minimum percentage cannot be greater than maximum percentage')


class Assignment(models.Model):
    STATUS_CHOICES = [
        ('published', 'Published'),
        ('draft', 'Draft'),
    ]
    
    instructor = models.ForeignKey(Account, on_delete=models.CASCADE, related_name='assignments', limit_choices_to={'role': 'instructor'})
    session = models.ForeignKey(Session, on_delete=models.CASCADE, related_name='assignments', null=True, blank=True, help_text="Leave blank for general assignments to all students")
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    instructions = models.TextField(help_text="Detailed instructions for students")
    attachment = models.FileField(upload_to='assignments/%Y/%m/', blank=True, null=True, help_text="Optional file attachment (PDF, DOC, etc.)")
    total_marks = models.IntegerField(default=100, validators=[MinValueValidator(1)])
    due_date = models.DateField()
    grade_scale = models.ForeignKey(GradeScale, on_delete=models.SET_NULL, null=True, blank=True, related_name='assignments', help_text="Grading scale to use for this assignment")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='draft')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'assignments'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['instructor', 'status']),
            models.Index(fields=['session', 'status']),
            models.Index(fields=['due_date']),
        ]
    
    def __str__(self):
        session_info = f" - {self.session.subject}" if self.session else " - All Sessions"
        return f"{self.title}{session_info}"
    
    def get_session_name(self):
        return self.session.subject if self.session else "All Sessions"
    
    def get_submission_count(self):
        return self.submissions.count()
    
    def is_overdue(self):
        return timezone.now().date() > self.due_date
    
    def days_until_due(self):
        delta = self.due_date - timezone.now().date()
        return delta.days
    
    def get_grade_scale(self):
        if self.grade_scale:
            return self.grade_scale
        return self.instructor.grade_scales.filter(is_default=True).first()
    
    def get_affected_students(self):
        if self.session:
            return Account.objects.filter(
                student_bookings__session=self.session,
                student_bookings__status__in=['confirmed', 'completed']
            ).distinct()
        else:
            return Account.objects.filter(
                student_bookings__session__instructor=self.instructor,
                student_bookings__status__in=['confirmed', 'completed']
            ).distinct()


class AssignmentSubmission(models.Model):
    STATUS_CHOICES = [
        ('submitted', 'Submitted'),
        ('graded', 'Graded'),
        ('returned', 'Returned'),
    ]
    
    assignment = models.ForeignKey(Assignment, on_delete=models.CASCADE, related_name='submissions')
    student = models.ForeignKey(Account, on_delete=models.CASCADE, related_name='assignment_submissions', limit_choices_to={'role': 'student'})
    submission_file = models.FileField(upload_to='assignment_submissions/%Y/%m/', help_text="Student's submitted work")
    submission_text = models.TextField(blank=True, help_text="Optional text submission")
    marks_obtained = models.IntegerField(null=True, blank=True, validators=[MinValueValidator(0)])
    feedback = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='submitted')
    submitted_at = models.DateTimeField(auto_now_add=True)
    graded_at = models.DateTimeField(null=True, blank=True)
    
    class Meta:
        db_table = 'assignment_submissions'
        ordering = ['-submitted_at']
        unique_together = ['assignment', 'student']
        indexes = [
            models.Index(fields=['assignment', 'status']),
            models.Index(fields=['student', 'status']),
        ]
    
    def __str__(self):
        return f"{self.student.get_full_name} - {self.assignment.title}"
    
    def is_late(self):
        return self.submitted_at.date() > self.assignment.due_date
    
    def get_percentage(self):
        if self.marks_obtained is not None and self.assignment.total_marks > 0:
            return (self.marks_obtained / self.assignment.total_marks) * 100
        return None
    
    def get_grade_letter(self):
        percentage = self.get_percentage()
        if percentage is None:
            return 'N/A'
        
        grade_scale = self.assignment.get_grade_scale()
        if grade_scale:
            return grade_scale.get_grade_for_percentage(percentage)
        
        if percentage >= 90:
            return 'A'
        elif percentage >= 80:
            return 'B'
        elif percentage >= 70:
            return 'C'
        elif percentage >= 60:
            return 'D'
        else:
            return 'F'
    
    def get_grade_color(self):
        grade_letter = self.get_grade_letter()
        grade_scale = self.assignment.get_grade_scale()
        
        if grade_scale:
            return grade_scale.get_grade_color(grade_letter)
        
        color_map = {
            'A': '#4CAF50',
            'B': '#8BC34A',
            'C': '#FF9800',
            'D': '#FF5722',
            'F': '#F44336'
        }
        return color_map.get(grade_letter, '#999999')


class Quiz(models.Model):
    STATUS_CHOICES = [
        ('published', 'Published'),
        ('draft', 'Draft'),
    ]
    
    instructor = models.ForeignKey(Account, on_delete=models.CASCADE, related_name='quizzes', limit_choices_to={'role': 'instructor'})
    session = models.ForeignKey(Session, on_delete=models.CASCADE, related_name='quizzes', null=True, blank=True, help_text="Leave blank for general quizzes")
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    duration_minutes = models.IntegerField(help_text="Quiz duration in minutes")
    total_marks = models.IntegerField(default=100, validators=[MinValueValidator(1)])
    pass_marks = models.IntegerField(help_text="Minimum marks required to pass")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='draft')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'quizzes'
        ordering = ['-created_at']
        verbose_name_plural = 'Quizzes'
        indexes = [
            models.Index(fields=['instructor', 'status']),
            models.Index(fields=['session', 'status']),
        ]
    
    def __str__(self):
        return self.title
    
    def get_session_name(self):
        return self.session.subject if self.session else "All Sessions"
    
    def get_questions_count(self):
        return self.questions.count()
    
    def get_total_attempts(self):
        return self.attempts.count()
    
    def get_average_score(self):
        avg = self.attempts.filter(status='completed').aggregate(avg=Avg('percentage'))['avg']
        return round(avg, 2) if avg else 0
    
    def get_pass_percentage(self):
        if self.total_marks > 0:
            return (self.pass_marks / self.total_marks) * 100
        return 0


class QuizQuestion(models.Model):
    QUESTION_TYPE_CHOICES = [
        ('multiple_choice', 'Multiple Choice'),
        ('true_false', 'True or False'),
    ]
    
    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name='questions')
    question_text = models.TextField()
    question_type = models.CharField(max_length=20, choices=QUESTION_TYPE_CHOICES, default='multiple_choice')
    marks = models.IntegerField(default=1, validators=[MinValueValidator(1)])
    order = models.IntegerField(default=0, help_text="Question order in quiz")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'quiz_questions'
        ordering = ['order', 'id']
        indexes = [
            models.Index(fields=['quiz', 'order']),
        ]
    
    def __str__(self):
        return f"{self.quiz.title} - Q{self.order}"
    
    def get_correct_answer(self):
        return self.choices.filter(is_correct=True).first()


class QuizChoice(models.Model):
    question = models.ForeignKey(QuizQuestion, on_delete=models.CASCADE, related_name='choices')
    choice_text = models.CharField(max_length=500)
    is_correct = models.BooleanField(default=False)
    order = models.IntegerField(default=0)
    
    class Meta:
        db_table = 'quiz_choices'
        ordering = ['order', 'id']
    
    def __str__(self):
        return f"{self.question.question_text[:50]} - {self.choice_text[:30]}"


class QuizAttempt(models.Model):
    STATUS_CHOICES = [
        ('in_progress', 'In Progress'),
        ('completed', 'Completed'),
        ('abandoned', 'Abandoned'),
    ]
    
    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name='attempts')
    student = models.ForeignKey(Account, on_delete=models.CASCADE, related_name='quiz_attempts', limit_choices_to={'role': 'student'})
    started_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    score = models.IntegerField(default=0)
    total_marks = models.IntegerField(default=0)
    percentage = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    time_taken_seconds = models.IntegerField(default=0, help_text="Time taken in seconds")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='in_progress')
    passed = models.BooleanField(default=False)
    
    class Meta:
        db_table = 'quiz_attempts'
        ordering = ['-started_at']
        indexes = [
            models.Index(fields=['quiz', 'student']),
            models.Index(fields=['student', 'status']),
        ]
    
    def __str__(self):
        return f"{self.student.get_full_name} - {self.quiz.title} - {self.score}/{self.total_marks}"
    
    def calculate_score(self):
        correct_answers = self.answers.filter(is_correct=True).count()
        self.score = correct_answers
        self.total_marks = self.quiz.get_questions_count()
        
        if self.total_marks > 0:
            self.percentage = (self.score / self.total_marks) * 100
            self.passed = self.score >= self.quiz.pass_marks
        
        self.save()
    
    def get_time_taken_display(self):
        hours = self.time_taken_seconds // 3600
        minutes = (self.time_taken_seconds % 3600) // 60
        seconds = self.time_taken_seconds % 60
        
        if hours > 0:
            return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
        else:
            return f"{minutes:02d}:{seconds:02d}"
    
    def get_attempt_number(self):
        return QuizAttempt.objects.filter(
            quiz=self.quiz,
            student=self.student,
            started_at__lte=self.started_at
        ).count()


class QuizAnswer(models.Model):
    attempt = models.ForeignKey(QuizAttempt, on_delete=models.CASCADE, related_name='answers')
    question = models.ForeignKey(QuizQuestion, on_delete=models.CASCADE)
    selected_choice = models.ForeignKey(QuizChoice, on_delete=models.CASCADE, null=True, blank=True)
    is_correct = models.BooleanField(default=False)
    answered_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        db_table = 'quiz_answers'
        unique_together = ['attempt', 'question']
    
    def __str__(self):
        return f"{self.attempt.student.get_full_name} - {self.question.question_text[:50]}"
    
    def save(self, *args, **kwargs):
        if self.selected_choice:
            self.is_correct = self.selected_choice.is_correct
        super().save(*args, **kwargs)


class Education(models.Model):
    user = models.ForeignKey(Account, on_delete=models.CASCADE, related_name='education')
    degree = models.CharField(max_length=255)
    university = models.CharField(max_length=255)
    from_date = models.DateField(null=True, blank=True)
    to_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'instructor_education'
        ordering = ['-to_date', '-from_date']
        verbose_name = 'Education'
        verbose_name_plural = 'Education'
        indexes = [
            models.Index(fields=['user', '-to_date']),
        ]
    
    def __str__(self):
        return f"{self.degree} from {self.university}"
    
    def get_duration_display(self):
        if self.from_date and self.to_date:
            return f"{self.from_date.year} - {self.to_date.year}"
        elif self.from_date:
            return f"{self.from_date.year} - Present"
        return "N/A"


class Experience(models.Model):
    user = models.ForeignKey(Account, on_delete=models.CASCADE, related_name='experience')
    company = models.CharField(max_length=255)
    position = models.CharField(max_length=255)
    from_date = models.DateField(null=True, blank=True)
    to_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'instructor_experience'
        ordering = ['-to_date', '-from_date']
        verbose_name = 'Experience'
        verbose_name_plural = 'Experiences'
        indexes = [
            models.Index(fields=['user', '-to_date']),
        ]
    
    def __str__(self):
        return f"{self.position} at {self.company}"
    
    def get_duration_display(self):
        if self.from_date and self.to_date:
            return f"{self.from_date.year} - {self.to_date.year}"
        elif self.from_date:
            return f"{self.from_date.year} - Present"
        return "N/A"
    
    def get_duration_years(self):
        if self.from_date and self.to_date:
            delta = self.to_date - self.from_date
            return round(delta.days / 365.25, 1)
        elif self.from_date:
            delta = timezone.now().date() - self.from_date
            return round(delta.days / 365.25, 1)
        return 0
