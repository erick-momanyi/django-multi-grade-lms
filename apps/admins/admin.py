from django.contrib import admin
from .models import Subject, DiscountCoupon, SystemNotification, PlatformSettings


from django.contrib import admin
from .models import Subject


@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):
    list_display = ['name', 'online_hourly_student_fee', 'in_person_hourly_student_fee', 'group_discount_per_student', 'max_group_discount', 'is_active', 'created_at']
    list_filter = ['is_active', 'created_at']
    search_fields = ['name', 'description']
    readonly_fields = ['created_at', 'updated_at', 'created_by']
    
    fieldsets = (
        ('Basic Information', {
            'fields': ('name', 'description', 'is_active')
        }),
        ('Online Session Hourly Rates', {
            'fields': ('online_hourly_student_fee', 'online_hourly_instructor_fee'),
        }),
        ('In-Person Session Hourly Rates', {
            'fields': ('in_person_hourly_student_fee', 'in_person_hourly_instructor_fee'),
        }),
        ('Group Discount Settings', {
            'fields': ('group_discount_per_student', 'max_group_discount'),
        }),
        ('Metadata', {
            'fields': ('created_by', 'created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )
    
    def save_model(self, request, obj, form, change):
        if not change:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)
        

@admin.register(DiscountCoupon)
class DiscountCouponAdmin(admin.ModelAdmin):
    list_display = ['code', 'discount_type', 'discount_value', 'used_count', 'max_uses', 'valid_from', 'valid_until', 'is_active']
    list_filter = ['discount_type', 'is_active', 'valid_from', 'valid_until']
    search_fields = ['code']
    readonly_fields = ['used_count', 'created_at', 'updated_at']
    filter_horizontal = ['instructors']
    fieldsets = (
        ('Coupon Details', {
            'fields': ('code', 'discount_type', 'discount_value', 'is_active')
        }),
        ('Usage Limits', {
            'fields': ('max_uses', 'used_count', 'min_amount')
        }),
        ('Validity Period', {
            'fields': ('valid_from', 'valid_until')
        }),
        ('Instructor Restrictions', {
            'fields': ('instructors',),
            'description': 'Leave empty to apply to all instructors'
        }),
        ('Metadata', {
            'fields': ('created_by', 'created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )
    
    def save_model(self, request, obj, form, change):
        if not change:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)


@admin.register(SystemNotification)
class SystemNotificationAdmin(admin.ModelAdmin):
    list_display = ['title', 'target_group', 'priority', 'is_active', 'created_at']
    list_filter = ['target_group', 'priority', 'is_active', 'created_at']
    search_fields = ['title', 'message']
    readonly_fields = ['created_at', 'updated_at']
    fieldsets = (
        ('Notification Content', {
            'fields': ('title', 'message')
        }),
        ('Targeting', {
            'fields': ('target_group', 'priority', 'is_active')
        }),
        ('Metadata', {
            'fields': ('created_by', 'created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )
    
    def save_model(self, request, obj, form, change):
        if not change:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)


@admin.register(PlatformSettings)
class PlatformSettingsAdmin(admin.ModelAdmin):
    list_display = ['__str__', 'minimum_payout_amount', 'max_students_per_booking', 'site_maintenance_mode', 'updated_at']
    readonly_fields = ['updated_at']
    fieldsets = (
        ('Financial Settings', {
            'fields': ('minimum_payout_amount',)
        }),
        ('Booking Settings', {
            'fields': ('max_students_per_booking', 'booking_cancellation_hours', 'allow_group_bookings')
        }),
        ('Approval Settings', {
            'fields': ('session_approval_required', 'instructor_approval_required')
        }),
        ('System Settings', {
            'fields': ('site_maintenance_mode',)
        }),
        ('Metadata', {
            'fields': ('updated_by', 'updated_at'),
            'classes': ('collapse',)
        }),
    )
    
    def has_add_permission(self, request):
        return not PlatformSettings.objects.exists()
    
    def has_delete_permission(self, request, obj=None):
        return False
    
    def save_model(self, request, obj, form, change):
        obj.updated_by = request.user
        super().save_model(request, obj, form, change)
