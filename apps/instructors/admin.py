from django.contrib import admin
from .models import (
    InstructorProfile, InstructorDocument, Session, Booking, 
    Review, Availability, PayoutRequest, Education, Experience
)

@admin.register(InstructorProfile)
class InstructorProfileAdmin(admin.ModelAdmin):
    list_display = ['user', 'specialization', 'is_approved', 'rating', 'total_reviews', 'total_sessions', 'experience_years', 'created_at']
    list_filter = ['is_approved', 'rating', 'created_at']
    search_fields = ['user__first_name', 'user__last_name', 'user__email', 'specialization']
    readonly_fields = ['rating', 'total_reviews', 'total_sessions', 'created_at', 'updated_at']
    fieldsets = (
        ('User Information', {
            'fields': ('user', 'is_approved')
        }),
        ('Profile Details', {
            'fields': ('bio', 'specialization', 'experience_years')
        }),
        ('Qualifications', {
            'fields': ('education', 'certifications', 'languages')
        }),
        ('Availability', {
            'fields': ('availability',)
        }),
        ('Statistics', {
            'fields': ('rating', 'total_reviews', 'total_sessions'),
            'classes': ('collapse',)
        }),
        ('Payment', {
            'fields': ('stripe_account_id',)
        }),
        ('Metadata', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )


@admin.register(InstructorDocument)
class InstructorDocumentAdmin(admin.ModelAdmin):
    list_display = ['instructor', 'document_type', 'document_name', 'status', 'uploaded_at', 'reviewed_by']
    list_filter = ['document_type', 'status', 'uploaded_at']
    search_fields = ['instructor__first_name', 'instructor__last_name', 'document_name']
    readonly_fields = ['uploaded_at', 'reviewed_at']
    fieldsets = (
        ('Document Information', {
            'fields': ('instructor', 'document_type', 'document_name', 'document_file')
        }),
        ('Review Status', {
            'fields': ('status', 'notes', 'reviewed_by', 'reviewed_at')
        }),
        ('Metadata', {
            'fields': ('uploaded_at',),
            'classes': ('collapse',)
        }),
    )


@admin.register(Session)
class SessionAdmin(admin.ModelAdmin):
    list_display = ['title', 'instructor', 'subject', 'get_session_types_display', 'status', 'created_at']
    list_filter = ['status', 'created_at', 'subject']
    search_fields = ['title', 'description', 'instructor__first_name', 'instructor__last_name', 'instructor__email']
    readonly_fields = ['created_at', 'updated_at', 'get_bookings_info']
    autocomplete_fields = ['instructor', 'subject']
    
    fieldsets = (
        ('Session Information', {
            'fields': ('instructor', 'subject', 'title', 'description', 'cover_image')
        }),
        ('Session Configuration', {
            'fields': ('available_session_types', 'status')
        }),
        ('Statistics', {
            'fields': ('get_bookings_info',),
            'classes': ('collapse',)
        }),
        ('Metadata', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )
    
    def get_session_types_display(self, obj):
        types = obj.get_session_types()
        return ', '.join([t.replace('_', ' ').title() for t in types])
    get_session_types_display.short_description = 'Session Types'
    
    def get_bookings_info(self, obj):
        if obj.pk:
            bookings_count = obj.get_bookings_count()
            total_students = obj.get_total_students_booked()
            total_earnings = obj.get_total_earnings()
            return f"Bookings: {bookings_count} | Students: {total_students} | Earnings: ${total_earnings}"
        return "No bookings yet"
    get_bookings_info.short_description = 'Booking Statistics'
    
    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        
        if change and 'status' in form.changed_data and obj.status == 'active':
            pass

@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ['booking_id', 'student', 'session', 'session_type', 'num_students', 'scheduled_date', 'scheduled_time', 'status', 'payment_status', 'final_amount']
    list_filter = ['status', 'payment_status', 'session_type', 'scheduled_date', 'created_at']
    search_fields = ['booking_id', 'student__first_name', 'student__last_name', 'student__email', 'session__title']
    readonly_fields = ['booking_id', 'created_at', 'updated_at', 'paid_at', 'cancelled_at']
    fieldsets = (
        ('Booking Information', {
            'fields': ('booking_id', 'student', 'session', 'session_type', 'num_students', 'additional_students_info')
        }),
        ('Student Details', {
            'fields': ('student_first_name', 'student_last_name', 'student_email', 'student_phone')
        }),
        ('Schedule', {
            'fields': ('scheduled_date', 'scheduled_time', 'end_time')
        }),
        ('Pricing', {
            'fields': ('base_price_per_student', 'base_total', 'group_discount_percentage', 'group_discount_amount', 
                      'subtotal_after_group_discount', 'coupon', 'coupon_discount', 'final_amount', 'instructor_earnings')
        }),
        ('Payment', {
            'fields': ('payment_status', 'payment_method', 'stripe_payment_intent_id', 'stripe_charge_id', 'paid_at')
        }),
        ('Meeting Details', {
            'fields': ('meeting_link', 'meeting_password', 'notes')
        }),
        ('Status', {
            'fields': ('status', 'cancelled_at', 'cancellation_reason', 'cancelled_by')
        }),
        ('Metadata', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ['student', 'instructor', 'rating', 'is_approved', 'is_flagged', 'created_at']
    list_filter = ['rating', 'is_approved', 'is_flagged', 'created_at']
    search_fields = ['student__first_name', 'student__last_name', 'instructor__first_name', 'instructor__last_name', 'comment']
    readonly_fields = ['created_at', 'updated_at']
    fieldsets = (
        ('Review Information', {
            'fields': ('booking', 'student', 'instructor', 'rating', 'comment')
        }),
        ('Moderation', {
            'fields': ('is_approved', 'is_flagged')
        }),
        ('Metadata', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )


@admin.register(Availability)
class AvailabilityAdmin(admin.ModelAdmin):
    list_display = ['instructor', 'day_of_week', 'start_time', 'end_time', 'is_available']
    list_filter = ['day_of_week', 'is_available']
    search_fields = ['instructor__first_name', 'instructor__last_name']
    fieldsets = (
        ('Availability Information', {
            'fields': ('instructor', 'day_of_week', 'start_time', 'end_time', 'is_available')
        }),
    )


@admin.register(PayoutRequest)
class PayoutRequestAdmin(admin.ModelAdmin):
    list_display = ['instructor', 'amount', 'status', 'created_at', 'processed_at', 'processed_by']
    list_filter = ['status', 'created_at', 'processed_at']
    search_fields = ['instructor__first_name', 'instructor__last_name', 'stripe_transfer_id']
    readonly_fields = ['created_at', 'updated_at', 'processed_at']
    fieldsets = (
        ('Payout Information', {
            'fields': ('instructor', 'amount', 'status')
        }),
        ('Processing', {
            'fields': ('stripe_transfer_id', 'notes', 'processed_by', 'processed_at')
        }),
        ('Metadata', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )


@admin.register(Education)
class EducationAdmin(admin.ModelAdmin):
    list_display = ['user', 'degree', 'university', 'from_date', 'to_date']
    list_filter = ['from_date', 'to_date']
    search_fields = ['user__first_name', 'user__last_name', 'degree', 'university']
    readonly_fields = ['created_at', 'updated_at']
    fieldsets = (
        ('Education Information', {
            'fields': ('user', 'degree', 'university', 'from_date', 'to_date')
        }),
        ('Metadata', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )


@admin.register(Experience)
class ExperienceAdmin(admin.ModelAdmin):
    list_display = ['user', 'position', 'company', 'from_date', 'to_date']
    list_filter = ['from_date', 'to_date']
    search_fields = ['user__first_name', 'user__last_name', 'position', 'company']
    readonly_fields = ['created_at', 'updated_at']
    fieldsets = (
        ('Experience Information', {
            'fields': ('user', 'position', 'company', 'from_date', 'to_date')
        }),
        ('Metadata', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )
