from django.db import models
from django.core.validators import MinValueValidator, MaxValueValidator
from django.utils import timezone
from apps.users.models import Account
from decimal import Decimal
import uuid
from django.db.models import Avg, Sum, Count, Q


class InstructorProfile(models.Model):
    user = models.OneToOneField(Account, on_delete=models.CASCADE, related_name='instructor_profile')
    bio = models.TextField(blank=True)
    specialization = models.CharField(max_length=255, blank=True, help_text="Primary area of expertise") 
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
        ).aggregate(total=Sum('instructor_earnings'))['total'] or Decimal('0.00')
        return total
    
    def get_available_balance(self):
        total_earnings = self.get_total_earnings()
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
        
        monthly_data = Booking.objects.filter(
            session__instructor=self.user,
            payment_status='completed',
            status='completed',
            scheduled_date__year=year
        ).annotate(
            month=TruncMonth('scheduled_date')
        ).values('month').annotate(
            total_earnings=Sum('instructor_earnings'),
            total_students=Sum('num_students')
        ).order_by('month')
        
        result = []
        for item in monthly_data:
            result.append({
                'month': item['month'],
                'earnings': item['total_earnings'] or Decimal('0.00'),
                'students': item['total_students'] or 0
            })
        
        return result
    
    def get_total_bookings(self):
        return Booking.objects.filter(
            session__instructor=self.user
        ).count()
        
    def has_stripe_connected(self):
        return bool(self.stripe_account_id and self.stripe_account_id.strip())

class InstructorDocument(models.Model):
    DOCUMENT_TYPE_CHOICES = [
        ('id', 'ID/Passport'),
        ('resume', 'Resume/CV'),
        ('certificate', 'Certificate'),
        ('degree', 'Degree'),
        ('other', 'Other'),
    ]
    
    STATUS_CHOICES = [
        ('pending', 'Pending Review'),
        ('approved', 'Approved'),
        ('rejected', 'Rejected'),
    ]
    
    instructor = models.ForeignKey(Account, on_delete=models.CASCADE, related_name='documents', limit_choices_to={'role': 'instructor'})
    document_type = models.CharField(max_length=20, choices=DOCUMENT_TYPE_CHOICES)
    document_file = models.FileField(upload_to='instructor_documents/%Y/%m/')
    document_name = models.CharField(max_length=255)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    notes = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(Account, on_delete=models.SET_NULL, null=True, blank=True, related_name='reviewed_documents')
    reviewed_at = models.DateTimeField(null=True, blank=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        db_table = 'instructor_documents'
        ordering = ['-uploaded_at']
    
    def __str__(self):
        return f"{self.instructor.get_full_name} - {self.get_document_type_display()}"


class Session(models.Model):
    STATUS_CHOICES = [
        ('active', 'Active'),
        ('inactive', 'Inactive'),
        ('pending', 'Pending Approval'),
    ]
    
    SESSION_TYPE_CHOICES = [
        ('virtual', 'Virtual'),
        ('physical', 'Physical'),
    ]
    
    instructor = models.ForeignKey(Account, on_delete=models.CASCADE, related_name='instructor_sessions', limit_choices_to={'role': 'instructor'})
    subject = models.ForeignKey('admins.Subject', on_delete=models.SET_NULL, null=True, blank=True, related_name='sessions', help_text="Attached by admin during approval")
    title = models.CharField(max_length=200)
    description = models.TextField()
    cover_image = models.ImageField(upload_to='sessions/covers/%Y/%m/', blank=True, null=True, help_text="Session cover image")
    available_session_types = models.CharField(max_length=50, default='virtual,physical', help_text="Comma-separated: virtual,physical")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'sessions'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['instructor', 'status']),
            models.Index(fields=['subject', 'status']),
        ]
    
    def __str__(self):
        return f"{self.title} - {self.instructor.get_full_name}"
    
    def get_cover_image(self):
        if self.cover_image:
            return self.cover_image.url
        return None
    
    def get_session_types(self):
        return [t.strip() for t in self.available_session_types.split(',') if t.strip()]
    
    def is_type_available(self, session_type):
        return session_type in self.get_session_types()
    
    def can_book(self):
        if self.status != 'active':
            return False, "Session is not available for booking"
        if not self.subject:
            return False, "Session pricing not configured"
        return True, "Available"
    
    def get_hourly_rate(self, session_type):
        if not self.subject:
            return Decimal('0.00')
        if session_type == 'virtual':
            return self.subject.online_hourly_student_fee or Decimal('0.00')
        else:
            return self.subject.in_person_hourly_student_fee or Decimal('0.00')
    
    def get_instructor_hourly_rate(self, session_type):
        if not self.subject:
            return Decimal('0.00')
        if session_type == 'virtual':
            return self.subject.online_hourly_instructor_fee or Decimal('0.00')
        else:
            return self.subject.in_person_hourly_instructor_fee or Decimal('0.00')
    
    def calculate_session_price(self, session_type, duration_hours, num_students=1):
        if not self.subject:
            return Decimal('0.00')
        
        hourly_rate = self.get_hourly_rate(session_type)
        base_price = hourly_rate * Decimal(str(duration_hours))
        
        discount_percentage = self.subject.calculate_group_discount(num_students)
        discount_amount = (base_price * num_students * discount_percentage) / Decimal('100')
        
        total_price = (base_price * num_students) - discount_amount
        return total_price
    
    def calculate_instructor_earnings(self, session_type, duration_hours, num_students=1):
        if not self.subject:
            return Decimal('0.00')
        
        hourly_rate = self.get_instructor_hourly_rate(session_type)
        base_earnings = hourly_rate * Decimal(str(duration_hours))
        
        discount_percentage = self.subject.calculate_group_discount(num_students)
        discount_amount = (base_earnings * num_students * discount_percentage) / Decimal('100')
        
        total_earnings = (base_earnings * num_students) - discount_amount
        return total_earnings
    
    def get_total_students_booked(self):
        return self.bookings.filter(status='completed').aggregate(total=Sum('num_students'))['total'] or 0
    
    def get_total_earnings(self):
        return self.bookings.filter(
            payment_status='completed',
            status='completed'
        ).aggregate(total=Sum('instructor_earnings'))['total'] or Decimal('0.00')
    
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
    
    SESSION_TYPE_CHOICES = [
        ('virtual', 'Virtual'),
        ('physical', 'Physical'),
    ]
    
    booking_id = models.CharField(max_length=50, unique=True, editable=False)
    duration_hours = models.DecimalField(max_digits=3, decimal_places=1, default=1.0)
    student = models.ForeignKey(Account, on_delete=models.CASCADE, related_name='student_bookings', help_text="Primary student who made the booking")
    session = models.ForeignKey(Session, on_delete=models.CASCADE, related_name='bookings')
    session_type = models.CharField(max_length=20, choices=SESSION_TYPE_CHOICES, help_text="Virtual or Physical")
    num_students = models.IntegerField(default=1, validators=[MinValueValidator(1)], help_text="Total number of students in this booking")
    additional_students_info = models.JSONField(default=dict, blank=True, help_text="Information about additional students")
    
    student_first_name = models.CharField(max_length=100, null=True, blank=True)
    student_last_name = models.CharField(max_length=100, null=True, blank=True)
    student_email = models.EmailField(null=True, blank=True)
    student_phone = models.CharField(max_length=20, null=True, blank=True)
    
    scheduled_date = models.DateField()
    scheduled_time = models.TimeField()
    end_time = models.TimeField()
    
    base_price_per_student = models.DecimalField(max_digits=10, decimal_places=2, default=0, help_text="Student fee per person per session")
    base_total = models.DecimalField(max_digits=10, decimal_places=2, default=0, help_text="Base price × number of students")
    group_discount_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=0, help_text="Applied group discount percentage")
    group_discount_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0, help_text="Total group discount amount")
    subtotal_after_group_discount = models.DecimalField(max_digits=10, decimal_places=2, default=0, help_text="Amount after group discount")
    
    coupon = models.ForeignKey('admins.DiscountCoupon', on_delete=models.SET_NULL, null=True, blank=True)
    coupon_discount = models.DecimalField(max_digits=10, decimal_places=2, default=0, help_text="Discount from coupon code")
    
    final_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0, help_text="Total amount paid by student")
    instructor_earnings = models.DecimalField(max_digits=10, decimal_places=2, default=0, help_text="Instructor earnings for this booking")
    
    payment_status = models.CharField(max_length=20, choices=PAYMENT_STATUS_CHOICES, default='pending')
    payment_method = models.CharField(max_length=50, blank=True)
    stripe_payment_intent_id = models.CharField(max_length=255, blank=True)
    stripe_charge_id = models.CharField(max_length=255, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    
    meeting_link = models.URLField(blank=True)
    meeting_password = models.CharField(max_length=100, blank=True)
    notes = models.TextField(blank=True, help_text="Student's notes or special requests")
    add_to_calendar = models.BooleanField(default=False, help_text="Student asked for a calendar invite with the confirmation")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancellation_reason = models.TextField(blank=True)
    cancelled_by = models.ForeignKey(Account, on_delete=models.SET_NULL, null=True, blank=True, related_name='cancelled_bookings')
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'bookings'
        ordering = ['-scheduled_date', '-scheduled_time']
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
        
        if self.scheduled_time and self.duration_hours and not self.end_time:
            from datetime import datetime, timedelta
            start_datetime = datetime.combine(self.scheduled_date, self.scheduled_time)
            end_datetime = start_datetime + timedelta(hours=float(self.duration_hours))
            self.end_time = end_datetime.time()
        
        super().save(*args, **kwargs)
    
    def is_group_booking(self):
        return self.num_students > 1
    
    def calculate_pricing(self):
        if not self.session or not self.session.subject:
            self.base_price_per_student = Decimal('0.00')
            self.base_total = Decimal('0.00')
            self.group_discount_percentage = Decimal('0.00')
            self.group_discount_amount = Decimal('0.00')
            self.subtotal_after_group_discount = Decimal('0.00')
            self.coupon_discount = Decimal('0.00')
            self.final_amount = Decimal('0.00')
            self.instructor_earnings = Decimal('0.00')
            return self.final_amount
        
        subject = self.session.subject
        
        if self.session_type == 'virtual':
            hourly_rate = subject.online_hourly_student_fee or Decimal('0.00')
            instructor_hourly_rate = subject.online_hourly_instructor_fee or Decimal('0.00')
        else:
            hourly_rate = subject.in_person_hourly_student_fee or Decimal('0.00')
            instructor_hourly_rate = subject.in_person_hourly_instructor_fee or Decimal('0.00')
        
        price_per_student = hourly_rate * Decimal(str(self.duration_hours))
        self.base_price_per_student = price_per_student
        self.base_total = price_per_student * self.num_students
        
        if self.num_students > 1 and subject.group_discount_per_student > 0:
            additional_students = self.num_students - 1
            self.group_discount_percentage = min(
                additional_students * subject.group_discount_per_student,
                subject.max_group_discount
            )
            self.group_discount_amount = (self.base_total * self.group_discount_percentage / Decimal('100'))
        else:
            self.group_discount_percentage = Decimal('0.00')
            self.group_discount_amount = Decimal('0.00')
        
        self.subtotal_after_group_discount = self.base_total - self.group_discount_amount
        
        if self.coupon:
            is_valid, message = self.coupon.is_valid(self.session.instructor)
            if is_valid:
                if self.coupon.discount_type == 'percentage':
                    self.coupon_discount = (self.subtotal_after_group_discount * self.coupon.discount_value / Decimal('100'))
                else:
                    self.coupon_discount = min(self.coupon.discount_value, self.subtotal_after_group_discount)
            else:
                self.coupon_discount = Decimal('0.00')
        else:
            self.coupon_discount = Decimal('0.00')
        
        self.final_amount = self.subtotal_after_group_discount - self.coupon_discount
        
        if self.final_amount < Decimal('0.00'):
            self.final_amount = Decimal('0.00')
        
        instructor_price_per_student = instructor_hourly_rate * Decimal(str(self.duration_hours))
        instructor_base_total = instructor_price_per_student * self.num_students
        
        if self.num_students > 1 and subject.group_discount_per_student > 0:
            instructor_discount = (instructor_base_total * self.group_discount_percentage / Decimal('100'))
            self.instructor_earnings = instructor_base_total - instructor_discount
        else:
            self.instructor_earnings = instructor_base_total
        
        return self.final_amount
    
    def get_pricing_breakdown(self):
        return {
            'num_students': self.num_students,
            'session_type': self.session_type,
            'duration_hours': float(self.duration_hours),
            'base_price_per_student': self.base_price_per_student,
            'base_total': self.base_total,
            'group_discount_percentage': self.group_discount_percentage,
            'group_discount_amount': self.group_discount_amount,
            'subtotal_after_group_discount': self.subtotal_after_group_discount,
            'coupon_discount': self.coupon_discount,
            'final_amount': self.final_amount,
            'instructor_earnings': self.instructor_earnings,
            'price_per_student': self.final_amount / self.num_students if self.num_students > 0 else self.final_amount,
            'total_savings': self.group_discount_amount + self.coupon_discount,
            'is_group': self.is_group_booking(),
        }
    
    def get_student_full_name(self):
        return f"{self.student_first_name} {self.student_last_name}"
    
    def can_cancel(self):
        if self.status in ['cancelled', 'completed']:
            return False, "Booking cannot be cancelled"
        
        from django.apps import apps
        PlatformSettings = apps.get_model('admins', 'PlatformSettings')
        settings = PlatformSettings.get_settings()
        
        from datetime import datetime, timedelta
        session_datetime = datetime.combine(self.scheduled_date, self.scheduled_time)
        
        if timezone.is_naive(session_datetime):
            session_datetime = timezone.make_aware(session_datetime)
        
        if timezone.now() > session_datetime - timedelta(hours=settings.booking_cancellation_hours):
            return False, f"Cannot cancel within {settings.booking_cancellation_hours} hours of session"
        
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
        hours = int(self.duration_hours)
        minutes = int((self.duration_hours % 1) * 60)
        if hours > 0 and minutes > 0:
            return f"{hours}h {minutes}m"
        elif hours > 0:
            return f"{hours}h"
        else:
            return f"{minutes}m"
        
    def get_total_students_at_datetime(self):
        """Get total number of students booked for this session at the same date, time, and duration"""
        overlapping_bookings = Booking.objects.filter(
            session=self.session,
            scheduled_date=self.scheduled_date,
            scheduled_time=self.scheduled_time,
            end_time=self.end_time,
            status__in=['pending', 'confirmed', 'completed']
        ).exclude(id=self.id)
        
        total_students = overlapping_bookings.aggregate(total=Sum('num_students'))['total'] or 0
        return total_students + self.num_students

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
