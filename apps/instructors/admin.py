from django.contrib import admin
from django.utils.html import format_html
from django.db.models import Count, Sum, Avg
from django.urls import reverse
from django.utils import timezone
from .models import (
    InstructorProfile, DiscountCoupon, Session, 
    Booking, Review, Availability, PayoutRequest,
    Announcement, Assignment, AssignmentSubmission,
    GradeScale, GradeLevel, Quiz, QuizQuestion,
    QuizChoice, QuizAttempt, QuizAnswer, Education,
    Experience, InstructorProfile, PlatformSettings
)
from django.utils.safestring import mark_safe


@admin.register(DiscountCoupon)
class DiscountCouponAdmin(admin.ModelAdmin):
    list_display = (
        'code', 'discount_display', 'usage_display', 'validity_status', 
        'is_active', 'valid_from_date', 'valid_until_date'
    )
    list_filter = ('discount_type', 'is_active', 'valid_from', 'valid_until')
    search_fields = ('code',)
    raw_id_fields = ('created_by',)
    filter_horizontal = ('instructors',)
    actions = ['activate_coupons', 'deactivate_coupons']
    readonly_fields = ('used_count', 'created_at', 'updated_at')
    
    fieldsets = (
        ('Coupon Details', {
            'fields': ('code', 'discount_type', 'discount_value', 'min_amount')
        }),
        ('Usage Limits', {
            'fields': ('max_uses', 'used_count')
        }),
        ('Validity Period', {
            'fields': ('valid_from', 'valid_until')
        }),
        ('Restrictions', {
            'fields': ('instructors',),
            'classes': ('collapse',)
        }),
        ('Status & Metadata', {
            'fields': ('is_active', 'created_by', 'created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )
    
    def formfield_for_manytomany(self, db_field, request, **kwargs):
        if db_field.name == "instructors":
            kwargs["queryset"] = db_field.related_model.objects.filter(role='instructor')
        return super().formfield_for_manytomany(db_field, request, **kwargs)
    
    def discount_display(self, obj):
        if obj.discount_type == 'percentage':
            return format_html('<strong>{}%</strong> off', obj.discount_value)
        return format_html('<strong>${}</strong> off', obj.discount_value)
    discount_display.short_description = 'Discount'
    
    def usage_display(self, obj):
        if obj.max_uses:
            percentage = (obj.used_count / obj.max_uses) * 100
            color = 'green' if percentage < 50 else 'orange' if percentage < 80 else 'red'
            return format_html(
                '<span style="color: {};">{}/{}</span>',
                color, obj.used_count, obj.max_uses
            )
        return f'{obj.used_count}/∞'
    usage_display.short_description = 'Usage'
    
    def validity_status(self, obj):
        is_valid, message = obj.is_valid()
        if is_valid:
            return format_html('<span style="color: green;">{}</span>', '✓ Valid')
        return format_html('<span style="color: red;">✗ {}</span>', message)
    validity_status.short_description = 'Status'
    
    def valid_from_date(self, obj):
        return obj.valid_from.strftime('%Y-%m-%d')
    valid_from_date.short_description = 'Valid From'
    
    def valid_until_date(self, obj):
        return obj.valid_until.strftime('%Y-%m-%d')
    valid_until_date.short_description = 'Valid Until'
    
    @admin.action(description='Activate selected coupons')
    def activate_coupons(self, request, queryset):
        updated = queryset.update(is_active=True)
        self.message_user(request, f'{updated} coupon(s) activated.')
    
    @admin.action(description='Deactivate selected coupons')
    def deactivate_coupons(self, request, queryset):
        updated = queryset.update(is_active=False)
        self.message_user(request, f'{updated} coupon(s) deactivated.')


@admin.register(Session)
class SessionAdmin(admin.ModelAdmin):
    list_display = (
        'subject_preview', 'instructor_name', 'duration_display', 
        'status_badge', 'price_display', 'group_discount_info', 'bookings_count'
    )
    list_filter = ('status', 'instructor', 'duration')
    search_fields = ('subject', 'instructor__email', 'instructor__first_name', 'instructor__last_name')
    raw_id_fields = ('instructor',)
    actions = ['activate_sessions', 'deactivate_sessions', 'archive_sessions', 'duplicate_sessions']
    readonly_fields = ('created_at', 'updated_at', 'duration_hours_display')
    
    fieldsets = (
        ('Session Information', {
            'fields': ('instructor', 'subject', 'description')
        }),
        ('Duration', {
            'fields': ('duration', 'duration_hours_display')
        }),
        ('Pricing', {
            'fields': ('base_price',)
        }),
        ('Group Discount Settings', {
            'fields': ('group_discount_per_student', 'max_group_discount'),
            'description': 'Configure per-student discount and maximum discount cap for group bookings.'
        }),
        ('Status', {
            'fields': ('status',)
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )
    
    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "instructor":
            kwargs["queryset"] = db_field.related_model.objects.filter(role='instructor')
        return super().formfield_for_foreignkey(db_field, request, **kwargs)
    
    def subject_preview(self, obj):
        return obj.subject[:40] + '...' if len(obj.subject) > 40 else obj.subject
    subject_preview.short_description = 'Subject'
    
    def instructor_name(self, obj):
        return obj.instructor.get_full_name
    instructor_name.short_description = 'Instructor'
    
    def duration_display(self, obj):
        hours = obj.duration // 60
        minutes = obj.duration % 60
        if hours > 0 and minutes > 0:
            return f"{hours}h {minutes}m"
        elif hours > 0:
            return f"{hours}h"
        else:
            return f"{minutes}m"
    duration_display.short_description = 'Duration'
    
    def duration_hours_display(self, obj):
        return f"{obj.get_duration_hours():.2f} hours"
    duration_hours_display.short_description = 'Duration (Hours)'
    
    def status_badge(self, obj):
        colors = {
            'active': '#4CAF50',
            'inactive': '#FF9800',
            'archived': '#9E9E9E'
        }
        return format_html(
            '<span style="background: {}; color: white; padding: 3px 8px; border-radius: 3px;">{}</span>',
            colors.get(obj.status, '#999'), obj.get_status_display()
        )
    status_badge.short_description = 'Status'
    
    def price_display(self, obj):
        return format_html('<strong>${}</strong> per student', obj.base_price)
    price_display.short_description = 'Base Price'
    
    def group_discount_info(self, obj):
        if obj.group_discount_per_student > 0:
            info = f"{obj.group_discount_per_student}% per student"
            if obj.max_group_discount > 0:
                info += f" (max {obj.max_group_discount}%)"
            return format_html(
                '<span style="color: #4CAF50;" title="Group discount available">{}</span>',
                info
            )
        # Fixed: No placeholder needed, so just return the HTML string directly
        # OR use format_html without placeholders
        return mark_safe('<span style="color: #999;">No discount</span>')
    
    def bookings_count(self, obj):
        count = obj.bookings.filter(status__in=['pending', 'confirmed', 'completed']).count()
        total_students = obj.bookings.filter(
            status__in=['pending', 'confirmed', 'completed']
        ).aggregate(total=Sum('num_students'))['total'] or 0
        
        return format_html(
            '<strong>{}</strong> bookings<br><small>{} total students</small>', 
            count, total_students
        )
    bookings_count.short_description = 'Bookings'
    
    @admin.action(description='Activate selected sessions')
    def activate_sessions(self, request, queryset):
        updated = queryset.update(status='active')
        self.message_user(request, f'{updated} session(s) activated.')
    
    @admin.action(description='Deactivate selected sessions')
    def deactivate_sessions(self, request, queryset):
        updated = queryset.update(status='inactive')
        self.message_user(request, f'{updated} session(s) deactivated.')
    
    @admin.action(description='Archive selected sessions')
    def archive_sessions(self, request, queryset):
        updated = queryset.update(status='archived')
        self.message_user(request, f'{updated} session(s) archived.')
    
    @admin.action(description='Duplicate selected sessions')
    def duplicate_sessions(self, request, queryset):
        count = 0
        for session in queryset:
            session.pk = None
            session.status = 'inactive'
            session.save()
            count += 1
        self.message_user(request, f'{count} session(s) duplicated.')

@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = (
        'student_name', 'instructor_name', 'rating_stars', 
        'comment_preview', 'approval_status', 'created_date'
    )
    list_filter = ('rating', 'is_approved', 'is_flagged', 'created_at')
    search_fields = ('student__email', 'instructor__email', 'comment')
    raw_id_fields = ('booking', 'student', 'instructor')
    actions = ['approve_reviews', 'flag_reviews', 'unflag_reviews']
    readonly_fields = ('created_at', 'updated_at')
    
    fieldsets = (
        ('Review Information', {
            'fields': ('booking', 'student', 'instructor', 'rating', 'comment')
        }),
        ('Moderation', {
            'fields': ('is_approved', 'is_flagged')
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )
    
    def student_name(self, obj):
        return obj.student.get_full_name
    student_name.short_description = 'Student'
    
    def instructor_name(self, obj):
        return obj.instructor.get_full_name
    instructor_name.short_description = 'Instructor'
    
    def rating_stars(self, obj):
        stars = '⭐' * obj.rating
        return format_html('<span title="{} stars">{}</span>', obj.rating, stars)
    rating_stars.short_description = 'Rating'
    
    def comment_preview(self, obj):
        return obj.comment[:60] + '...' if len(obj.comment) > 60 else obj.comment
    comment_preview.short_description = 'Comment'
    
    def approval_status(self, obj):
        if obj.is_flagged:
            return format_html('<span style="color: red;">{}</span>', '🚩 Flagged')
        if obj.is_approved:
            return format_html('<span style="color: green;">{}</span>', '✓ Approved')
        return format_html('<span style="color: orange;">{}</span>', '⏳ Pending')
    approval_status.short_description = 'Status'
    
    def created_date(self, obj):
        return obj.created_at.strftime('%Y-%m-%d')
    created_date.short_description = 'Date'
    
    @admin.action(description='Approve selected reviews')
    def approve_reviews(self, request, queryset):
        updated = queryset.update(is_approved=True, is_flagged=False)
        self.message_user(request, f'{updated} review(s) approved.')
    
    @admin.action(description='Flag selected reviews')
    def flag_reviews(self, request, queryset):
        updated = queryset.update(is_flagged=True)
        self.message_user(request, f'{updated} review(s) flagged.')
    
    @admin.action(description='Unflag selected reviews')
    def unflag_reviews(self, request, queryset):
        updated = queryset.update(is_flagged=False)
        self.message_user(request, f'{updated} review(s) unflagged.')


@admin.register(Availability)
class AvailabilityAdmin(admin.ModelAdmin):
    list_display = (
        'instructor_name', 'day_display', 'time_range', 
        'availability_status', 'duration_display'
    )
    list_filter = ('day_of_week', 'is_available', 'instructor')
    search_fields = ('instructor__email', 'instructor__first_name', 'instructor__last_name')
    raw_id_fields = ('instructor',)
    actions = ['enable_slots', 'disable_slots']
    
    fieldsets = (
        ('Availability Details', {
            'fields': ('instructor', 'day_of_week', 'start_time', 'end_time', 'is_available')
        }),
    )
    
    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "instructor":
            kwargs["queryset"] = db_field.related_model.objects.filter(role='instructor')
        return super().formfield_for_foreignkey(db_field, request, **kwargs)
    
    def instructor_name(self, obj):
        return obj.instructor.get_full_name
    instructor_name.short_description = 'Instructor'
    
    def day_display(self, obj):
        return obj.get_day_of_week_display()
    day_display.short_description = 'Day'
    
    def time_range(self, obj):
        return f"{obj.start_time.strftime('%H:%M')} - {obj.end_time.strftime('%H:%M')}"
    time_range.short_description = 'Time'
    
    def availability_status(self, obj):
        if obj.is_available:
            return format_html('<span style="color: green;">{}</span>', '✓ Available')
        return format_html('<span style="color: red;">{}</span>', '✗ Unavailable')
    availability_status.short_description = 'Status'
    
    def duration_display(self, obj):
        from datetime import datetime, timedelta
        start = datetime.combine(datetime.today(), obj.start_time)
        end = datetime.combine(datetime.today(), obj.end_time)
        duration = (end - start).seconds // 60
        hours = duration // 60
        minutes = duration % 60
        if hours > 0 and minutes > 0:
            return f"{hours}h {minutes}m"
        elif hours > 0:
            return f"{hours}h"
        else:
            return f"{minutes}m"
    duration_display.short_description = 'Duration'
    
    @admin.action(description='Enable selected availability slots')
    def enable_slots(self, request, queryset):
        updated = queryset.update(is_available=True)
        self.message_user(request, f'{updated} slot(s) enabled.')
    
    @admin.action(description='Disable selected availability slots')
    def disable_slots(self, request, queryset):
        updated = queryset.update(is_available=False)
        self.message_user(request, f'{updated} slot(s) disabled.')


@admin.register(PayoutRequest)
class PayoutRequestAdmin(admin.ModelAdmin):
    list_display = (
        'instructor_name', 'amount_display', 'status_badge', 
        'request_date', 'processed_date'
    )
    list_filter = ('status', 'created_at', 'processed_at')
    search_fields = ('instructor__email', 'instructor__first_name', 'instructor__last_name')
    raw_id_fields = ('instructor', 'processed_by')
    actions = ['approve_payouts', 'reject_payouts']
    readonly_fields = ('created_at', 'updated_at')
    
    fieldsets = (
        ('Payout Information', {
            'fields': ('instructor', 'amount', 'status')
        }),
        ('Processing Details', {
            'fields': ('stripe_transfer_id', 'notes', 'processed_at', 'processed_by')
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )
    
    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "instructor":
            kwargs["queryset"] = db_field.related_model.objects.filter(role='instructor')
        return super().formfield_for_foreignkey(db_field, request, **kwargs)
    
    def instructor_name(self, obj):
        return obj.instructor.get_full_name
    instructor_name.short_description = 'Instructor'
    
    def amount_display(self, obj):
        return format_html('<strong>${}</strong>', obj.amount)
    amount_display.short_description = 'Amount'
    
    def status_badge(self, obj):
        colors = {
            'pending': '#FF9800',
            'processing': '#2196F3',
            'completed': '#4CAF50',
            'rejected': '#F44336'
        }
        return format_html(
            '<span style="background: {}; color: white; padding: 3px 8px; border-radius: 3px;">{}</span>',
            colors.get(obj.status, '#999'), obj.get_status_display()
        )
    status_badge.short_description = 'Status'
    
    def request_date(self, obj):
        return obj.created_at.strftime('%Y-%m-%d')
    request_date.short_description = 'Requested'
    
    def processed_date(self, obj):
        return obj.processed_at.strftime('%Y-%m-%d') if obj.processed_at else '-'
    processed_date.short_description = 'Processed'
    
    @admin.action(description='Approve selected payout requests')
    def approve_payouts(self, request, queryset):
        updated = queryset.filter(status='pending').update(
            status='completed',
            processed_at=timezone.now(),
            processed_by=request.user
        )
        self.message_user(request, f'{updated} payout(s) approved.')
    
    @admin.action(description='Reject selected payout requests')
    def reject_payouts(self, request, queryset):
        updated = queryset.filter(status='pending').update(
            status='rejected',
            processed_at=timezone.now(),
            processed_by=request.user
        )
        self.message_user(request, f'{updated} payout(s) rejected.')


@admin.register(Announcement)
class AnnouncementAdmin(admin.ModelAdmin):
    list_display = (
        'title_preview', 'instructor_name', 'session_info', 
        'status_badge', 'created_date', 'updated_date'
    )
    list_filter = ('status', 'created_at', 'instructor')
    search_fields = ('title', 'description', 'instructor__email', 'instructor__first_name', 'instructor__last_name', 'session__subject')
    raw_id_fields = ('instructor', 'session')
    actions = ['publish_announcements', 'draft_announcements']
    readonly_fields = ('created_at', 'updated_at', 'affected_students_count')
    
    fieldsets = (
        ('Announcement Details', {
            'fields': ('instructor', 'session', 'title', 'description')
        }),
        ('Status', {
            'fields': ('status',)
        }),
        ('Audience', {
            'fields': ('affected_students_count',),
            'classes': ('collapse',)
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )
    
    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "instructor":
            kwargs["queryset"] = db_field.related_model.objects.filter(role='instructor')
        return super().formfield_for_foreignkey(db_field, request, **kwargs)
    
    def title_preview(self, obj):
        return obj.title[:50] + '...' if len(obj.title) > 50 else obj.title
    title_preview.short_description = 'Title'
    
    def instructor_name(self, obj):
        return obj.instructor.get_full_name
    instructor_name.short_description = 'Instructor'
    
    def session_info(self, obj):
        if obj.session:
            session_name = obj.session.subject[:30] + '...' if len(obj.session.subject) > 30 else obj.session.subject
            return format_html(
                '<span title="{}">{}</span>',
                obj.session.subject, session_name
            )
        return format_html('<span style="color: #2196F3;">All Sessions</span>')
    session_info.short_description = 'Session'
    
    def status_badge(self, obj):
        colors = {
            'published': '#4CAF50',
            'draft': '#FF9800'
        }
        return format_html(
            '<span style="background: {}; color: white; padding: 3px 8px; border-radius: 3px;">{}</span>',
            colors.get(obj.status, '#999'), obj.get_status_display()
        )
    status_badge.short_description = 'Status'
    
    def created_date(self, obj):
        return obj.created_at.strftime('%Y-%m-%d %H:%M')
    created_date.short_description = 'Created'
    
    def updated_date(self, obj):
        return obj.updated_at.strftime('%Y-%m-%d %H:%M')
    updated_date.short_description = 'Updated'
    
    def affected_students_count(self, obj):
        students = obj.get_affected_students()
        count = students.count()
        if count > 0:
            return format_html(
                '<strong>{}</strong> student{} will see this announcement',
                count, 's' if count != 1 else ''
            )
        return format_html('<span style="color: #999;">No students enrolled yet</span>')
    affected_students_count.short_description = 'Audience Reach'
    
    @admin.action(description='Publish selected announcements')
    def publish_announcements(self, request, queryset):
        updated = queryset.update(status='published')
        self.message_user(request, f'{updated} announcement(s) published.')
    
    @admin.action(description='Move selected announcements to draft')
    def draft_announcements(self, request, queryset):
        updated = queryset.update(status='draft')
        self.message_user(request, f'{updated} announcement(s) moved to draft.')


class GradeLevelInline(admin.TabularInline):
    model = GradeLevel
    extra = 1
    fields = ('letter', 'min_percentage', 'max_percentage', 'gpa_value', 'color', 'description')


@admin.register(GradeScale)
class GradeScaleAdmin(admin.ModelAdmin):
    list_display = (
        'name', 'instructor_name', 'is_default_badge', 
        'grade_count', 'created_date'
    )
    list_filter = ('is_default', 'created_at', 'instructor')
    search_fields = ('name', 'instructor__email', 'instructor__first_name', 'instructor__last_name')
    raw_id_fields = ('instructor',)
    actions = ['set_as_default', 'duplicate_scale']
    readonly_fields = ('created_at', 'updated_at')
    inlines = [GradeLevelInline]
    
    fieldsets = (
        ('Grade Scale Information', {
            'fields': ('instructor', 'name', 'is_default')
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )
    
    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "instructor":
            kwargs["queryset"] = db_field.related_model.objects.filter(role='instructor')
        return super().formfield_for_foreignkey(db_field, request, **kwargs)
    
    def instructor_name(self, obj):
        return obj.instructor.get_full_name
    instructor_name.short_description = 'Instructor'
    
    def is_default_badge(self, obj):
        if obj.is_default:
            return format_html(
                '<span style="background: #4CAF50; color: white; padding: 3px 8px; border-radius: 3px;">✓ Default</span>'
            )
        return format_html('<span style="color: #999;">-</span>')
    is_default_badge.short_description = 'Default'
    
    def grade_count(self, obj):
        count = obj.grade_levels.count()
        return format_html('<strong>{}</strong> grade{}', count, 's' if count != 1 else '')
    grade_count.short_description = 'Grade Levels'
    
    def created_date(self, obj):
        return obj.created_at.strftime('%Y-%m-%d')
    created_date.short_description = 'Created'
    
    @admin.action(description='Set selected scale as default')
    def set_as_default(self, request, queryset):
        if queryset.count() > 1:
            self.message_user(request, 'Please select only one grade scale to set as default.', level='error')
            return
        
        scale = queryset.first()
        scale.is_default = True
        scale.save()
        self.message_user(request, f'"{scale.name}" set as default grade scale.')
    
    @admin.action(description='Duplicate selected grade scale')
    def duplicate_scale(self, request, queryset):
        count = 0
        for scale in queryset:
            grade_levels = list(scale.grade_levels.all())
            
            scale.pk = None
            scale.name = f"{scale.name} (Copy)"
            scale.is_default = False
            scale.save()
            
            for level in grade_levels:
                level.pk = None
                level.grade_scale = scale
                level.save()
            
            count += 1
        
        self.message_user(request, f'{count} grade scale(s) duplicated.')


@admin.register(GradeLevel)
class GradeLevelAdmin(admin.ModelAdmin):
    list_display = (
        'letter_display', 'grade_scale_name', 'percentage_range',
        'gpa_display', 'color_preview', 'description'
    )
    list_filter = ('grade_scale__instructor', 'grade_scale')
    search_fields = ('letter', 'description', 'grade_scale__name')
    raw_id_fields = ('grade_scale',)
    
    fieldsets = (
        ('Grade Information', {
            'fields': ('grade_scale', 'letter', 'description')
        }),
        ('Percentage Range', {
            'fields': ('min_percentage', 'max_percentage')
        }),
        ('Additional Settings', {
            'fields': ('gpa_value', 'color')
        }),
    )
    
    def letter_display(self, obj):
        return format_html(
            '<strong style="font-size: 16px; color: {};">{}</strong>',
            obj.color, obj.letter
        )
    letter_display.short_description = 'Grade'
    
    def grade_scale_name(self, obj):
        return obj.grade_scale.name
    grade_scale_name.short_description = 'Grade Scale'
    
    def percentage_range(self, obj):
        return format_html(
            '<strong>{}%</strong> - <strong>{}%</strong>',
            obj.min_percentage, obj.max_percentage
        )
    percentage_range.short_description = 'Range'
    
    def gpa_display(self, obj):
        if obj.gpa_value:
            return format_html('<strong>{}</strong>', obj.gpa_value)
        return '-'
    gpa_display.short_description = 'GPA'
    
    def color_preview(self, obj):
        return format_html(
            '<span style="display: inline-block; width: 30px; height: 20px; background: {}; border: 1px solid #ddd; border-radius: 3px;"></span>',
            obj.color
        )
    color_preview.short_description = 'Color'


@admin.register(Assignment)
class AssignmentAdmin(admin.ModelAdmin):
    list_display = (
        'title_preview', 'instructor_name', 'session_info', 
        'total_marks', 'due_date_display', 'submission_count',
        'status_badge', 'created_date'
    )
    list_filter = ('status', 'due_date', 'created_at', 'instructor')
    search_fields = ('title', 'description', 'instructor__email', 'instructor__first_name', 'instructor__last_name', 'session__subject')
    raw_id_fields = ('instructor', 'session', 'grade_scale')
    actions = ['publish_assignments', 'draft_assignments']
    readonly_fields = ('created_at', 'updated_at', 'affected_students_count', 'submission_count_display', 'attachment_link')
    
    fieldsets = (
        ('Assignment Details', {
            'fields': ('instructor', 'session', 'title', 'description', 'instructions')
        }),
        ('Grading & Deadline', {
            'fields': ('total_marks', 'grade_scale', 'due_date')
        }),
        ('Attachment', {
            'fields': ('attachment', 'attachment_link'),
            'classes': ('collapse',)
        }),
        ('Status', {
            'fields': ('status',)
        }),
        ('Statistics', {
            'fields': ('affected_students_count', 'submission_count_display'),
            'classes': ('collapse',)
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )
    
    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "instructor":
            kwargs["queryset"] = db_field.related_model.objects.filter(role='instructor')
        return super().formfield_for_foreignkey(db_field, request, **kwargs)
    
    def title_preview(self, obj):
        return obj.title[:50] + '...' if len(obj.title) > 50 else obj.title
    title_preview.short_description = 'Title'
    
    def instructor_name(self, obj):
        return obj.instructor.get_full_name
    instructor_name.short_description = 'Instructor'
    
    def session_info(self, obj):
        if obj.session:
            session_name = obj.session.subject[:30] + '...' if len(obj.session.subject) > 30 else obj.session.subject
            return format_html(
                '<span title="{}">{}</span>',
                obj.session.subject, session_name
            )
        return format_html('<span style="color: #2196F3;">All Sessions</span>')
    session_info.short_description = 'Session'
    
    def due_date_display(self, obj):
        days_until = obj.days_until_due()
        if days_until < 0:
            return format_html(
                '<span style="color: #F44336;" title="Overdue">{} (overdue)</span>',
                obj.due_date.strftime('%Y-%m-%d')
            )
        elif days_until <= 7:
            return format_html(
                '<span style="color: #FF9800;" title="Due soon">{} ({} days)</span>',
                obj.due_date.strftime('%Y-%m-%d'), days_until
            )
        return format_html(
            '<span>{} ({} days)</span>',
            obj.due_date.strftime('%Y-%m-%d'), days_until
        )
    due_date_display.short_description = 'Due Date'
    
    def submission_count(self, obj):
        count = obj.get_submission_count()
        students = obj.get_affected_students().count()
        if students > 0:
            percentage = (count / students) * 100
            color = '#4CAF50' if percentage >= 80 else '#FF9800' if percentage >= 50 else '#F44336'
            return format_html(
                '<strong style="color: {};">{}</strong> / {} ({:.0f}%)',
                color, count, students, percentage
            )
        return format_html('<strong>{}</strong> / 0', count)
    submission_count.short_description = 'Submissions'
    
    def status_badge(self, obj):
        colors = {
            'published': '#4CAF50',
            'draft': '#FF9800'
        }
        return format_html(
            '<span style="background: {}; color: white; padding: 3px 8px; border-radius: 3px;">{}</span>',
            colors.get(obj.status, '#999'), obj.get_status_display()
        )
    status_badge.short_description = 'Status'
    
    def created_date(self, obj):
        return obj.created_at.strftime('%Y-%m-%d')
    created_date.short_description = 'Created'
    
    def affected_students_count(self, obj):
        students = obj.get_affected_students()
        count = students.count()
        if count > 0:
            return format_html(
                '<strong>{}</strong> student{} will see this assignment',
                count, 's' if count != 1 else ''
            )
        return format_html('<span style="color: #999;">No students enrolled yet</span>')
    affected_students_count.short_description = 'Audience Reach'
    
    def submission_count_display(self, obj):
        count = obj.get_submission_count()
        return format_html('<strong>{}</strong> submission{}', count, 's' if count != 1 else '')
    submission_count_display.short_description = 'Total Submissions'
    
    def attachment_link(self, obj):
        if obj.attachment:
            return format_html(
                '<a href="{}" target="_blank" class="btn btn-sm btn-primary">Download Attachment</a>',
                obj.attachment.url
            )
        return format_html('<span style="color: #999;">No attachment</span>')
    attachment_link.short_description = 'Attachment File'
    
    @admin.action(description='Publish selected assignments')
    def publish_assignments(self, request, queryset):
        updated = queryset.update(status='published')
        self.message_user(request, f'{updated} assignment(s) published.')
    
    @admin.action(description='Move selected assignments to draft')
    def draft_assignments(self, request, queryset):
        updated = queryset.update(status='draft')
        self.message_user(request, f'{updated} assignment(s) moved to draft.')


@admin.register(AssignmentSubmission)
class AssignmentSubmissionAdmin(admin.ModelAdmin):
    list_display = (
        'student_name', 'assignment_title', 'marks_display', 
        'grade_letter', 'status_badge', 'late_indicator', 'submitted_date'
    )
    list_filter = ('status', 'submitted_at', 'graded_at')
    search_fields = (
        'student__email', 'student__first_name', 'student__last_name',
        'assignment__title'
    )
    raw_id_fields = ('assignment', 'student')
    actions = ['mark_as_graded', 'mark_as_returned']
    readonly_fields = ('submitted_at', 'graded_at', 'percentage_display', 'late_status')
    
    fieldsets = (
        ('Submission Information', {
            'fields': ('assignment', 'student', 'submission_file', 'submission_text')
        }),
        ('Grading', {
            'fields': ('marks_obtained', 'percentage_display', 'feedback', 'status')
        }),
        ('Status', {
            'fields': ('late_status',),
            'classes': ('collapse',)
        }),
        ('Timestamps', {
            'fields': ('submitted_at', 'graded_at'),
            'classes': ('collapse',)
        }),
    )
    
    def student_name(self, obj):
        return obj.student.get_full_name
    student_name.short_description = 'Student'
    
    def assignment_title(self, obj):
        title = obj.assignment.title
        return title[:40] + '...' if len(title) > 40 else title
    assignment_title.short_description = 'Assignment'
    
    def marks_display(self, obj):
        if obj.marks_obtained is not None:
            percentage = obj.get_percentage()
            color = '#4CAF50' if percentage >= 70 else '#FF9800' if percentage >= 50 else '#F44336'
            return format_html(
                '<strong style="color: {};">{}</strong> / {} ({:.1f}%)',
                color, obj.marks_obtained, obj.assignment.total_marks, percentage
            )
        return format_html('<span style="color: #999;">Not graded</span>')
    marks_display.short_description = 'Marks'
    
    def grade_letter(self, obj):
        grade = obj.get_grade_letter()
        if grade == 'N/A':
            return format_html('<span style="color: #999;">{}</span>', grade)
        
        color = obj.get_grade_color()
        return format_html(
            '<strong style="color: {}; font-size: 16px;">{}</strong>',
            color, grade
        )
    grade_letter.short_description = 'Grade'
    
    def status_badge(self, obj):
        colors = {
            'submitted': '#2196F3',
            'graded': '#FF9800',
            'returned': '#4CAF50'
        }
        return format_html(
            '<span style="background: {}; color: white; padding: 3px 8px; border-radius: 3px;">{}</span>',
            colors.get(obj.status, '#999'), obj.get_status_display()
        )
    status_badge.short_description = 'Status'
    
    def late_indicator(self, obj):
        if obj.is_late():
            return format_html(
                '<span style="color: #F44336;" title="Submitted after due date">⚠️ Late</span>'
            )
        return format_html('<span style="color: #4CAF50;">✓ On time</span>')
    late_indicator.short_description = 'Timeliness'
    
    def submitted_date(self, obj):
        return obj.submitted_at.strftime('%Y-%m-%d %H:%M')
    submitted_date.short_description = 'Submitted'
    
    def percentage_display(self, obj):
        percentage = obj.get_percentage()
        if percentage is not None:
            return format_html('<strong>{:.1f}%</strong>', percentage)
        return 'Not graded yet'
    percentage_display.short_description = 'Percentage'
    
    def late_status(self, obj):
        if obj.is_late():
            days_late = (obj.submitted_at.date() - obj.assignment.due_date).days
            return format_html(
                '<span style="color: #F44336;">Submitted {} day{} late</span>',
                days_late, 's' if days_late != 1 else ''
            )
        return format_html('<span style="color: #4CAF50;">Submitted on time</span>')
    late_status.short_description = 'Late Status'
    
    @admin.action(description='Mark selected submissions as graded')
    def mark_as_graded(self, request, queryset):
        updated = queryset.update(status='graded', graded_at=timezone.now())
        self.message_user(request, f'{updated} submission(s) marked as graded.')
    
    @admin.action(description='Mark selected submissions as returned')
    def mark_as_returned(self, request, queryset):
        updated = queryset.update(status='returned')
        self.message_user(request, f'{updated} submission(s) marked as returned.')

@admin.register(Quiz)
class QuizAdmin(admin.ModelAdmin):
    list_display = (
        'title_preview', 'instructor_name', 'session_info', 
        'duration_display', 'marks_info', 'questions_count',
        'attempts_count', 'status_badge', 'created_date'
    )
    list_filter = ('status', 'created_at', 'instructor')
    search_fields = ('title', 'description', 'instructor__email', 'instructor__first_name', 'instructor__last_name', 'session__subject')
    raw_id_fields = ('instructor', 'session')
    actions = ['publish_quizzes', 'draft_quizzes', 'duplicate_quizzes']
    readonly_fields = ('created_at', 'updated_at', 'questions_count_display', 'attempts_count_display', 'average_score_display')
    
    fieldsets = (
        ('Quiz Information', {
            'fields': ('instructor', 'session', 'title', 'description')
        }),
        ('Quiz Settings', {
            'fields': ('duration_minutes', 'total_marks', 'pass_marks')
        }),
        ('Status', {
            'fields': ('status',)
        }),
        ('Statistics', {
            'fields': ('questions_count_display', 'attempts_count_display', 'average_score_display'),
            'classes': ('collapse',)
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )
    
    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "instructor":
            kwargs["queryset"] = db_field.related_model.objects.filter(role='instructor')
        return super().formfield_for_foreignkey(db_field, request, **kwargs)
    
    def title_preview(self, obj):
        return obj.title[:50] + '...' if len(obj.title) > 50 else obj.title
    title_preview.short_description = 'Title'
    
    def instructor_name(self, obj):
        return obj.instructor.get_full_name
    instructor_name.short_description = 'Instructor'
    
    def session_info(self, obj):
        if obj.session:
            session_name = obj.session.subject[:30] + '...' if len(obj.session.subject) > 30 else obj.session.subject
            return format_html(
                '<span title="{}">{}</span>',
                obj.session.subject, session_name
            )
        return format_html('<span style="color: #2196F3;">All Sessions</span>')
    session_info.short_description = 'Session'
    
    def duration_display(self, obj):
        return format_html('<strong>{}</strong> minutes', obj.duration_minutes)
    duration_display.short_description = 'Duration'
    
    def marks_info(self, obj):
        pass_percentage = obj.get_pass_percentage()
        return format_html(
            '<strong>{}</strong> total<br><small>{} pass ({:.0f}%)</small>',
            obj.total_marks, obj.pass_marks, pass_percentage
        )
    marks_info.short_description = 'Marks'
    
    def questions_count(self, obj):
        count = obj.get_questions_count()
        if count > 0:
            return format_html('<strong>{}</strong> question{}', count, 's' if count != 1 else '')
        return format_html('<span style="color: #F44336;">No questions</span>')
    questions_count.short_description = 'Questions'
    
    def attempts_count(self, obj):
        count = obj.get_total_attempts()
        avg_score = obj.get_average_score()
        if count > 0:
            return format_html(
                '<strong>{}</strong> attempt{}<br><small>Avg: {}%</small>',
                count, 's' if count != 1 else '', avg_score
            )
        return format_html('<span style="color: #999;">No attempts</span>')
    attempts_count.short_description = 'Attempts'
    
    def status_badge(self, obj):
        colors = {
            'published': '#4CAF50',
            'draft': '#FF9800'
        }
        return format_html(
            '<span style="background: {}; color: white; padding: 3px 8px; border-radius: 3px;">{}</span>',
            colors.get(obj.status, '#999'), obj.get_status_display()
        )
    status_badge.short_description = 'Status'
    
    def created_date(self, obj):
        return obj.created_at.strftime('%Y-%m-%d')
    created_date.short_description = 'Created'
    
    def questions_count_display(self, obj):
        count = obj.get_questions_count()
        return format_html('<strong>{}</strong> question{}', count, 's' if count != 1 else '')
    questions_count_display.short_description = 'Total Questions'
    
    def attempts_count_display(self, obj):
        count = obj.get_total_attempts()
        return format_html('<strong>{}</strong> attempt{}', count, 's' if count != 1 else '')
    attempts_count_display.short_description = 'Total Attempts'
    
    def average_score_display(self, obj):
        avg = obj.get_average_score()
        if avg > 0:
            color = '#4CAF50' if avg >= 70 else '#FF9800' if avg >= 50 else '#F44336'
            return format_html('<strong style="color: {};">{:.2f}%</strong>', color, avg)
        return format_html('<span style="color: #999;">No data</span>')
    average_score_display.short_description = 'Average Score'
    
    @admin.action(description='Publish selected quizzes')
    def publish_quizzes(self, request, queryset):
        updated = queryset.update(status='published')
        self.message_user(request, f'{updated} quiz(zes) published.')
    
    @admin.action(description='Move selected quizzes to draft')
    def draft_quizzes(self, request, queryset):
        updated = queryset.update(status='draft')
        self.message_user(request, f'{updated} quiz(zes) moved to draft.')
    
    @admin.action(description='Duplicate selected quizzes')
    def duplicate_quizzes(self, request, queryset):
        count = 0
        for quiz in queryset:
            questions = list(quiz.questions.all())
            
            quiz.pk = None
            quiz.title = f"{quiz.title} (Copy)"
            quiz.status = 'draft'
            quiz.save()
            
            for question in questions:
                choices = list(question.choices.all())
                question.pk = None
                question.quiz = quiz
                question.save()
                
                for choice in choices:
                    choice.pk = None
                    choice.question = question
                    choice.save()
            
            count += 1
        
        self.message_user(request, f'{count} quiz(zes) duplicated.')


class QuizChoiceInline(admin.TabularInline):
    model = QuizChoice
    extra = 1
    fields = ('choice_text', 'is_correct', 'order')


@admin.register(QuizQuestion)
class QuizQuestionAdmin(admin.ModelAdmin):
    list_display = (
        'question_preview', 'quiz_title', 'question_type_badge', 
        'marks_display', 'order_display', 'correct_answer_preview', 'created_date'
    )
    list_filter = ('question_type', 'quiz__instructor', 'created_at')
    search_fields = ('question_text', 'quiz__title')
    raw_id_fields = ('quiz',)
    actions = ['move_up', 'move_down']
    readonly_fields = ('created_at', 'updated_at', 'choices_count')
    inlines = [QuizChoiceInline]
    
    fieldsets = (
        ('Question Details', {
            'fields': ('quiz', 'question_text', 'question_type', 'marks', 'order')
        }),
        ('Statistics', {
            'fields': ('choices_count',),
            'classes': ('collapse',)
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )
    
    def question_preview(self, obj):
        return obj.question_text[:60] + '...' if len(obj.question_text) > 60 else obj.question_text
    question_preview.short_description = 'Question'
    
    def quiz_title(self, obj):
        title = obj.quiz.title
        return title[:40] + '...' if len(title) > 40 else title
    quiz_title.short_description = 'Quiz'
    
    def question_type_badge(self, obj):
        colors = {
            'multiple_choice': '#2196F3',
            'true_false': '#9C27B0'
        }
        return format_html(
            '<span style="background: {}; color: white; padding: 3px 8px; border-radius: 3px;">{}</span>',
            colors.get(obj.question_type, '#999'), obj.get_question_type_display()
        )
    question_type_badge.short_description = 'Type'
    
    def marks_display(self, obj):
        return format_html('<strong>{}</strong> mark{}', obj.marks, 's' if obj.marks != 1 else '')
    marks_display.short_description = 'Marks'
    
    def order_display(self, obj):
        return format_html('<strong>#{}</strong>', obj.order)
    order_display.short_description = 'Order'
    
    def correct_answer_preview(self, obj):
        correct = obj.get_correct_answer()
        if correct:
            answer_text = correct.choice_text[:30] + '...' if len(correct.choice_text) > 30 else correct.choice_text
            return format_html(
                '<span style="color: #4CAF50;" title="{}">✓ {}</span>',
                correct.choice_text, answer_text
            )
        return format_html('<span style="color: #F44336;">No correct answer set</span>')
    correct_answer_preview.short_description = 'Correct Answer'
    
    def created_date(self, obj):
        return obj.created_at.strftime('%Y-%m-%d')
    created_date.short_description = 'Created'
    
    def choices_count(self, obj):
        count = obj.choices.count()
        return format_html('<strong>{}</strong> choice{}', count, 's' if count != 1 else '')
    choices_count.short_description = 'Total Choices'
    
    @admin.action(description='Move selected questions up')
    def move_up(self, request, queryset):
        for question in queryset:
            if question.order > 1:
                question.order -= 1
                question.save()
        self.message_user(request, f'{queryset.count()} question(s) moved up.')
    
    @admin.action(description='Move selected questions down')
    def move_down(self, request, queryset):
        for question in queryset:
            question.order += 1
            question.save()
        self.message_user(request, f'{queryset.count()} question(s) moved down.')


@admin.register(QuizChoice)
class QuizChoiceAdmin(admin.ModelAdmin):
    list_display = (
        'choice_preview', 'question_preview', 'is_correct_badge', 
        'order_display', 'quiz_info'
    )
    list_filter = ('is_correct', 'question__quiz__instructor')
    search_fields = ('choice_text', 'question__question_text', 'question__quiz__title')
    raw_id_fields = ('question',)
    
    fieldsets = (
        ('Choice Details', {
            'fields': ('question', 'choice_text', 'is_correct', 'order')
        }),
    )
    
    def choice_preview(self, obj):
        return obj.choice_text[:50] + '...' if len(obj.choice_text) > 50 else obj.choice_text
    choice_preview.short_description = 'Choice'
    
    def question_preview(self, obj):
        text = obj.question.question_text
        return text[:40] + '...' if len(text) > 40 else text
    question_preview.short_description = 'Question'
    
    def is_correct_badge(self, obj):
        if obj.is_correct:
            return format_html(
                '<span style="background: #4CAF50; color: white; padding: 3px 8px; border-radius: 3px;">✓ Correct</span>'
            )
        return format_html('<span style="color: #999;">Incorrect</span>')
    is_correct_badge.short_description = 'Status'
    
    def order_display(self, obj):
        return format_html('<strong>#{}</strong>', obj.order)
    order_display.short_description = 'Order'
    
    def quiz_info(self, obj):
        quiz_title = obj.question.quiz.title[:30] + '...' if len(obj.question.quiz.title) > 30 else obj.question.quiz.title
        return format_html(
            '<span title="{}">{}</span>',
            obj.question.quiz.title, quiz_title
        )
    quiz_info.short_description = 'Quiz'


@admin.register(QuizAttempt)
class QuizAttemptAdmin(admin.ModelAdmin):
    list_display = (
        'student_name', 'quiz_title', 'score_display', 
        'percentage_display', 'pass_status', 'time_taken_display',
        'attempt_number', 'status_badge', 'completed_date'
    )
    list_filter = ('status', 'passed', 'completed_at', 'started_at')
    search_fields = (
        'student__email', 'student__first_name', 'student__last_name',
        'quiz__title'
    )
    raw_id_fields = ('quiz', 'student')
    actions = ['mark_completed', 'mark_abandoned']
    readonly_fields = ('started_at', 'completed_at', 'score', 'total_marks', 'percentage', 'passed', 'time_taken_seconds', 'attempt_number_display')
    
    fieldsets = (
        ('Attempt Information', {
            'fields': ('quiz', 'student', 'status')
        }),
        ('Score Details', {
            'fields': ('score', 'total_marks', 'percentage', 'passed')
        }),
        ('Timing', {
            'fields': ('started_at', 'completed_at', 'time_taken_seconds')
        }),
        ('Statistics', {
            'fields': ('attempt_number_display',),
            'classes': ('collapse',)
        }),
    )
    
    def student_name(self, obj):
        return obj.student.get_full_name
    student_name.short_description = 'Student'
    
    def quiz_title(self, obj):
        title = obj.quiz.title
        return title[:40] + '...' if len(title) > 40 else title
    quiz_title.short_description = 'Quiz'
    
    def score_display(self, obj):
        if obj.status == 'completed':
            color = '#4CAF50' if obj.passed else '#F44336'
            return format_html(
                '<strong style="color: {};">{}</strong> / {}',
                color, obj.score, obj.total_marks
            )
        return format_html('<span style="color: #999;">In progress</span>')
    score_display.short_description = 'Score'
    
    def percentage_display(self, obj):
        if obj.status == 'completed':
            color = '#4CAF50' if obj.percentage >= 70 else '#FF9800' if obj.percentage >= 50 else '#F44336'
            return format_html(
                '<strong style="color: {};">{:.1f}%</strong>',
                color, obj.percentage
            )
        return format_html('<span style="color: #999;">-</span>')
    percentage_display.short_description = 'Percentage'
    
    def pass_status(self, obj):
        if obj.status == 'completed':
            if obj.passed:
                return format_html(
                    '<span style="background: #4CAF50; color: white; padding: 3px 8px; border-radius: 3px;">✓ Passed</span>'
                )
            return format_html(
                '<span style="background: #F44336; color: white; padding: 3px 8px; border-radius: 3px;">✗ Failed</span>'
            )
        return format_html('<span style="color: #999;">-</span>')
    pass_status.short_description = 'Result'
    
    def time_taken_display(self, obj):
        if obj.status == 'completed':
            return format_html('<strong>{}</strong>', obj.get_time_taken_display())
        return format_html('<span style="color: #999;">In progress</span>')
    time_taken_display.short_description = 'Time Taken'
    
    def attempt_number(self, obj):
        return format_html('<strong>#{}</strong>', obj.get_attempt_number())
    attempt_number.short_description = 'Attempt'
    
    def status_badge(self, obj):
        colors = {
            'in_progress': '#2196F3',
            'completed': '#4CAF50',
            'abandoned': '#9E9E9E'
        }
        return format_html(
            '<span style="background: {}; color: white; padding: 3px 8px; border-radius: 3px;">{}</span>',
            colors.get(obj.status, '#999'), obj.get_status_display()
        )
    status_badge.short_description = 'Status'
    
    def completed_date(self, obj):
        if obj.completed_at:
            return obj.completed_at.strftime('%Y-%m-%d %H:%M')
        return format_html('<span style="color: #999;">Not completed</span>')
    completed_date.short_description = 'Completed'
    
    def attempt_number_display(self, obj):
        return format_html(
            'Attempt <strong>#{}</strong> for this student on this quiz',
            obj.get_attempt_number()
        )
    attempt_number_display.short_description = 'Attempt Number'
    
    @admin.action(description='Mark selected attempts as completed')
    def mark_completed(self, request, queryset):
        updated = queryset.filter(status='in_progress').update(
            status='completed',
            completed_at=timezone.now()
        )
        self.message_user(request, f'{updated} attempt(s) marked as completed.')
    
    @admin.action(description='Mark selected attempts as abandoned')
    def mark_abandoned(self, request, queryset):
        updated = queryset.filter(status='in_progress').update(status='abandoned')
        self.message_user(request, f'{updated} attempt(s) marked as abandoned.')


@admin.register(QuizAnswer)
class QuizAnswerAdmin(admin.ModelAdmin):
    list_display = (
        'student_name', 'quiz_title', 'question_preview', 
        'selected_answer', 'correctness_badge', 'answered_date'
    )
    list_filter = ('is_correct', 'answered_at')
    search_fields = (
        'attempt__student__email', 'attempt__student__first_name', 'attempt__student__last_name',
        'question__question_text', 'attempt__quiz__title'
    )
    raw_id_fields = ('attempt', 'question', 'selected_choice')
    readonly_fields = ('answered_at', 'is_correct')
    
    fieldsets = (
        ('Answer Information', {
            'fields': ('attempt', 'question', 'selected_choice', 'is_correct')
        }),
        ('Timestamp', {
            'fields': ('answered_at',),
            'classes': ('collapse',)
        }),
    )
    
    def student_name(self, obj):
        return obj.attempt.student.get_full_name
    student_name.short_description = 'Student'
    
    def quiz_title(self, obj):
        title = obj.attempt.quiz.title
        return title[:30] + '...' if len(title) > 30 else title
    quiz_title.short_description = 'Quiz'
    
    def question_preview(self, obj):
        text = obj.question.question_text
        return text[:50] + '...' if len(text) > 50 else text
    question_preview.short_description = 'Question'
    
    def selected_answer(self, obj):
        if obj.selected_choice:
            answer_text = obj.selected_choice.choice_text[:40] + '...' if len(obj.selected_choice.choice_text) > 40 else obj.selected_choice.choice_text
            return format_html('<span title="{}">{}</span>', obj.selected_choice.choice_text, answer_text)
        return format_html('<span style="color: #999;">Not answered</span>')
    selected_answer.short_description = 'Selected Answer'
    
    def correctness_badge(self, obj):
        if obj.is_correct:
            return format_html(
                '<span style="background: #4CAF50; color: white; padding: 3px 8px; border-radius: 3px;">✓ Correct</span>'
            )
        return format_html(
            '<span style="background: #F44336; color: white; padding: 3px 8px; border-radius: 3px;">✗ Incorrect</span>'
        )
    correctness_badge.short_description = 'Result'
    
    def answered_date(self, obj):
        return obj.answered_at.strftime('%Y-%m-%d %H:%M')
    answered_date.short_description = 'Answered'

@admin.register(Education)
class EducationAdmin(admin.ModelAdmin):
    list_display = (
        'user_name', 'degree', 'university', 
        'duration_display', 'created_date'
    )
    list_filter = ('created_at', 'to_date')
    search_fields = (
        'user__email', 'user__first_name', 'user__last_name',
        'degree', 'university'
    )
    raw_id_fields = ('user',)
    actions = ['export_education']
    readonly_fields = ('created_at', 'updated_at', 'duration_years')
    
    fieldsets = (
        ('User Information', {
            'fields': ('user',)
        }),
        ('Education Details', {
            'fields': ('degree', 'university')
        }),
        ('Duration', {
            'fields': ('from_date', 'to_date', 'duration_years')
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )
    
    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "user":
            kwargs["queryset"] = db_field.related_model.objects.filter(role='instructor')
        return super().formfield_for_foreignkey(db_field, request, **kwargs)
    
    def user_name(self, obj):
        return obj.user.get_full_name
    user_name.short_description = 'Instructor'
    
    def duration_display(self, obj):
        duration = obj.get_duration_display()
        if 'Present' in duration:
            return format_html(
                '<span style="color: #4CAF50;" title="Currently studying">{}</span>',
                duration
            )
        return duration
    duration_display.short_description = 'Duration'
    
    def created_date(self, obj):
        return obj.created_at.strftime('%Y-%m-%d')
    created_date.short_description = 'Added'
    
    def duration_years(self, obj):
        if obj.from_date and obj.to_date:
            years = (obj.to_date - obj.from_date).days / 365.25
            return format_html('<strong>{:.1f}</strong> years', years)
        elif obj.from_date:
            years = (timezone.now().date() - obj.from_date).days / 365.25
            return format_html('<strong>{:.1f}</strong> years (ongoing)', years)
        return format_html('<span style="color: #999;">N/A</span>')
    duration_years.short_description = 'Total Duration'
    
    @admin.action(description='Export selected education records')
    def export_education(self, request, queryset):
        self.message_user(request, 'Export functionality to be implemented.')


@admin.register(Experience)
class ExperienceAdmin(admin.ModelAdmin):
    list_display = (
        'user_name', 'position', 'company', 
        'duration_display', 'years_display', 'created_date'
    )
    list_filter = ('created_at', 'to_date')
    search_fields = (
        'user__email', 'user__first_name', 'user__last_name',
        'position', 'company'
    )
    raw_id_fields = ('user',)
    actions = ['export_experience']
    readonly_fields = ('created_at', 'updated_at', 'total_years')
    
    fieldsets = (
        ('User Information', {
            'fields': ('user',)
        }),
        ('Experience Details', {
            'fields': ('company', 'position')
        }),
        ('Duration', {
            'fields': ('from_date', 'to_date', 'total_years')
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )
    
    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "user":
            kwargs["queryset"] = db_field.related_model.objects.filter(role='instructor')
        return super().formfield_for_foreignkey(db_field, request, **kwargs)
    
    def user_name(self, obj):
        return obj.user.get_full_name
    user_name.short_description = 'Instructor'
    
    def duration_display(self, obj):
        duration = obj.get_duration_display()
        if 'Present' in duration:
            return format_html(
                '<span style="color: #4CAF50;" title="Currently working">{}</span>',
                duration
            )
        return duration
    duration_display.short_description = 'Duration'
    
    def years_display(self, obj):
        years = obj.get_duration_years()
        if years > 0:
            color = '#4CAF50' if years >= 3 else '#FF9800' if years >= 1 else '#2196F3'
            return format_html(
                '<strong style="color: {};">{:.1f}</strong> years',
                color, years
            )
        return format_html('<span style="color: #999;">N/A</span>')
    years_display.short_description = 'Years'
    
    def created_date(self, obj):
        return obj.created_at.strftime('%Y-%m-%d')
    created_date.short_description = 'Added'
    
    def total_years(self, obj):
        years = obj.get_duration_years()
        if years > 0:
            status = 'ongoing' if not obj.to_date else 'completed'
            return format_html(
                '<strong>{:.1f}</strong> years ({})',
                years, status
            )
        return format_html('<span style="color: #999;">N/A</span>')
    total_years.short_description = 'Total Duration'
    
    @admin.action(description='Export selected experience records')
    def export_experience(self, request, queryset):
        self.message_user(request, 'Export functionality to be implemented.')

@admin.register(PlatformSettings)
class PlatformSettingsAdmin(admin.ModelAdmin):
    list_display = [
        'platform_fee_display', 'instructor_share_display', 
        'minimum_payout_display', 'tax_display', 'last_updated', 'updated_by'
    ]
    fieldsets = (
        ('Fee Settings', {
            'fields': ('platform_fee_per_student', 'instructor_share_percentage'),
            'description': 'Configure platform fees and instructor revenue share.'
        }),
        ('Payout Settings', {
            'fields': ('minimum_payout_amount',),
            'description': 'Set minimum amount required for payout requests.'
        }),
        ('Tax Settings', {
            'fields': ('tax_percentage',),
            'description': 'Configure tax percentage applied to bookings.'
        }),
        ('Metadata', {
            'fields': ('updated_by',),
            'classes': ('collapse',)
        }),
    )
    readonly_fields = ('updated_by',)
    
    def has_add_permission(self, request):
        return not PlatformSettings.objects.exists()
    
    def has_delete_permission(self, request, obj=None):
        return False
    
    def save_model(self, request, obj, form, change):
        obj.updated_by = request.user
        super().save_model(request, obj, form, change)
    
    def platform_fee_display(self, obj):
        return format_html('<strong>${}</strong> per student', obj.platform_fee_per_student)
    platform_fee_display.short_description = 'Platform Fee'
    
    def instructor_share_display(self, obj):
        return format_html('<strong>{}%</strong> of revenue', obj.instructor_share_percentage)
    instructor_share_display.short_description = 'Instructor Share'
    
    def minimum_payout_display(self, obj):
        return format_html('<strong>${}</strong> minimum', obj.minimum_payout_amount)
    minimum_payout_display.short_description = 'Min Payout'
    
    def tax_display(self, obj):
        if obj.tax_percentage > 0:
            return format_html('<strong>{}%</strong>', obj.tax_percentage)
        return format_html('<span style="color: #999;">No tax</span>')
    tax_display.short_description = 'Tax Rate'
    
    def last_updated(self, obj):
        return obj.updated_at.strftime('%Y-%m-%d %H:%M')
    last_updated.short_description = 'Last Updated'


@admin.register(InstructorProfile)
class InstructorProfileAdmin(admin.ModelAdmin):
    list_display = (
        'user', 'hourly_rate', 'rating_display', 'total_sessions', 
        'is_approved', 'subjects_preview', 'earnings_display', 'created_date'
    )
    list_filter = ('is_approved', 'rating', 'experience_years')
    search_fields = ('user__email', 'user__first_name', 'user__last_name', 'subjects')
    raw_id_fields = ('user',)
    actions = ['approve_instructors', 'unapprove_instructors']
    readonly_fields = (
        'rating', 'total_reviews', 'total_sessions', 'created_at', 'updated_at',
        'total_earnings_display', 'instructor_earnings_display', 'platform_fees_display',
        'available_balance_display', 'students_taught_display'
    )
    
    fieldsets = (
        ('Instructor Information', {
            'fields': ('user', 'bio', 'subjects', 'hourly_rate')
        }),
        ('Experience & Education', {
            'fields': ('experience_years', 'education', 'certifications', 'languages')
        }),
        ('Statistics', {
            'fields': ('rating', 'total_reviews', 'total_sessions'),
            'classes': ('collapse',)
        }),
        ('Earnings & Revenue', {
            'fields': (
                'total_earnings_display', 'platform_fees_display', 
                'instructor_earnings_display', 'available_balance_display',
                'students_taught_display'
            ),
            'classes': ('collapse',)
        }),
        ('Payment Information', {
            'fields': ('stripe_account_id',),
            'classes': ('collapse',)
        }),
        ('Approval Status', {
            'fields': ('is_approved',)
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )
    
    def subjects_preview(self, obj):
        return obj.subjects[:50] + '...' if len(obj.subjects) > 50 else obj.subjects
    subjects_preview.short_description = 'Subjects'
    
    def created_date(self, obj):
        return obj.created_at.strftime('%Y-%m-%d') if obj.created_at else '-'
    created_date.short_description = 'Created'
    
    def rating_display(self, obj):
        if obj.rating > 0:
            stars = '⭐' * int(obj.rating)
            return format_html(
                '<span title="{} stars">{} ({} reviews)</span>',
                obj.rating, stars, obj.total_reviews
            )
        return '-'
    rating_display.short_description = 'Rating'
    
    def earnings_display(self, obj):
        earnings = obj.get_instructor_earnings()
        return format_html(
            '<strong style="color: #4CAF50;">${}</strong>', 
            f"{earnings:,.2f}"
        )
    earnings_display.short_description = 'Earnings'
    
    def total_earnings_display(self, obj):
        total = obj.get_total_earnings()
        return format_html(
            '<strong>${}</strong>', 
            f"{total:,.2f}"
        )
    total_earnings_display.short_description = 'Total Revenue (All Bookings)'
    
    def instructor_earnings_display(self, obj):
        earnings = obj.get_instructor_earnings()
        settings = PlatformSettings.get_settings()
        return format_html(
            '<strong style="color: #4CAF50; font-size: 16px;">${}</strong><br>'
            '<small style="color: #666;">{}% of revenue after platform fees</small>',
            f"{earnings:,.2f}", 
            f"{settings.instructor_share_percentage:.0f}"
        )
    instructor_earnings_display.short_description = 'Instructor Share'
    
    def platform_fees_display(self, obj):
        fees = obj.get_platform_fees()
        settings = PlatformSettings.get_settings()
        students = obj.get_total_students_taught()
        return format_html(
            '<strong style="color: #FF9800;">${}</strong><br>'
            '<small style="color: #666;">{} students × ${} per student</small>',
            f"{fees:,.2f}", 
            students, 
            f"{settings.platform_fee_per_student:.2f}"
        )
    platform_fees_display.short_description = 'Platform Fees'
    
    def available_balance_display(self, obj):
        balance = obj.get_available_balance()
        color = '#4CAF50' if balance > 0 else '#999'
        return format_html(
            '<strong style="color: {}; font-size: 16px;">${}</strong><br>'
            '<small style="color: #666;">Available for payout</small>',
            color, 
            f"{balance:,.2f}"
        )
    available_balance_display.short_description = 'Available Balance'
    
    def students_taught_display(self, obj):
        total_students = obj.get_total_students_taught()
        unique_students = obj.get_unique_students_count()
        return format_html(
            '<strong>{}</strong> total students<br>'
            '<small style="color: #666;">{} unique students</small>',
            total_students, 
            unique_students
        )
    students_taught_display.short_description = 'Students Taught'
    
    @admin.action(description='Approve selected instructors')
    def approve_instructors(self, request, queryset):
        updated = queryset.update(is_approved=True)
        self.message_user(request, f'{updated} instructor(s) approved.')
    
    @admin.action(description='Unapprove selected instructors')
    def unapprove_instructors(self, request, queryset):
        updated = queryset.update(is_approved=False)
        self.message_user(request, f'{updated} instructor(s) unapproved.')

@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = (
        'booking_id', 'student_name', 'session_subject', 'num_students_display',
        'scheduled_datetime', 'amount_display', 'instructor_earnings_display',
        'payment_status_badge', 'status_badge'
    )
    list_filter = ('payment_status', 'status', 'scheduled_date', 'num_students')
    search_fields = ('booking_id', 'student__email', 'student__first_name', 'student__last_name', 'session__subject')
    raw_id_fields = ('student', 'session', 'coupon', 'cancelled_by')
    date_hierarchy = 'scheduled_date'
    actions = ['mark_confirmed', 'mark_completed', 'export_bookings']
    readonly_fields = (
        'booking_id', 'base_price', 'group_discount_percentage', 'group_discount_amount',
        'coupon_discount', 'platform_fee', 'tax_amount', 'final_amount', 'end_time', 
        'pricing_breakdown_display', 'instructor_earnings_breakdown',
        'created_at', 'updated_at', 'paid_at', 'meeting_link', 'meeting_password',
        'cancelled_at', 'cancellation_reason', 'cancelled_by', 
    )
    
    fieldsets = (
        ('Booking Information', {
            'fields': ('booking_id', 'student', 'session')
        }),
        ('Group Information', {
            'fields': ('num_students', 'additional_students_info'),
            'description': 'For group bookings, specify the total number of students and their details.'
        }),
        ('Schedule', {
            'fields': ('scheduled_date', 'scheduled_time', 'end_time')
        }),
        ('Pricing Breakdown', {
            'fields': (
                'base_price', 'group_discount_percentage', 'group_discount_amount',
                'coupon', 'coupon_discount', 'platform_fee', 'tax_amount', 'final_amount', 
                'pricing_breakdown_display'
            )
        }),
        ('Revenue Distribution', {
            'fields': ('instructor_earnings_breakdown',),
            'classes': ('collapse',)
        }),
        ('Payment Details', {
            'fields': (
                'payment_status', 'payment_method', 'stripe_payment_intent_id',
                'stripe_charge_id', 'paid_at'
            )
        }),
        ('Meeting Details', {
            'fields': ('meeting_link', 'meeting_password'),
            'classes': ('collapse',)
        }),
        ('Additional Information', {
            'fields': ('notes', 'status')
        }),
        ('Cancellation', {
            'fields': ('cancelled_at', 'cancellation_reason', 'cancelled_by'),
            'classes': ('collapse',)
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )
    
    def student_name(self, obj):
        if obj and obj.student:
            return obj.student.get_full_name
        return 'N/A'
    student_name.short_description = 'Student'
    
    def session_subject(self, obj):
        if obj and obj.session:
            subject = obj.session.subject
            return subject[:40] + '...' if len(subject) > 40 else subject
        return 'N/A'
    session_subject.short_description = 'Session'
    
    def num_students_display(self, obj):
        if not obj:
            return 'N/A'
        
        if obj.is_group_booking():
            return format_html(
                '<span style="background: #4CAF50; color: white; padding: 3px 8px; border-radius: 3px;" title="Group booking">{} students</span>',
                obj.num_students
            )
        return format_html(
            '<span style="background: #2196F3; color: white; padding: 3px 8px; border-radius: 3px;">{}</span>',
            'Individual'
        )
    num_students_display.short_description = 'Type'
    
    def scheduled_datetime(self, obj):
        if not obj:
            return 'N/A'
        
        end_time_str = obj.end_time.strftime('%H:%M') if obj.end_time else 'N/A'
        return format_html(
            '<strong>{}</strong><br><small>{} - {}</small>',
            obj.scheduled_date.strftime('%Y-%m-%d'),
            obj.scheduled_time.strftime('%H:%M'),
            end_time_str
        )
    scheduled_datetime.short_description = 'Scheduled'
    
    def amount_display(self, obj):
        if not obj:
            return 'N/A'
        
        breakdown = obj.get_pricing_breakdown()
        if breakdown['total_savings'] > 0:
            return format_html(
                '<span style="text-decoration: line-through; color: #999;">${}</span><br>'
                '<strong>${}</strong><br>'
                '<small style="color: #4CAF50;">Save ${}</small>',
                f"{breakdown['base_total']:.2f}",
                f"{obj.final_amount:.2f}",
                f"{breakdown['total_savings']:.2f}"
            )
        return format_html('<strong>${}</strong>', f"{obj.final_amount:.2f}")
    amount_display.short_description = 'Student Pays'
    
    def instructor_earnings_display(self, obj):
        if not obj:
            return 'N/A'
        
        if obj.payment_status == 'completed' and obj.status == 'completed':
            earnings = obj.get_instructor_earnings()
            return format_html(
                '<strong style="color: #4CAF50;">${}</strong>',
                f"{earnings:,.2f}"
            )
        return format_html('<span style="color: #999;">{}</span>', 'Pending')
    instructor_earnings_display.short_description = 'Instructor Earns'
    
    def pricing_breakdown_display(self, obj):
        if not obj:
            return 'N/A'
        
        breakdown = obj.get_pricing_breakdown()
        settings = PlatformSettings.get_settings()
        
        html = f"""
        <table style="width: 100%; border-collapse: collapse;">
            <tr><td><strong>Number of Students:</strong></td><td>{breakdown['num_students']}</td></tr>
            <tr><td><strong>Base Price per Student:</strong></td><td>${breakdown['base_price_per_student']:.2f}</td></tr>
            <tr><td><strong>Base Total:</strong></td><td>${breakdown['base_total']:.2f}</td></tr>
        """
        
        if breakdown['group_discount_amount'] > 0:
            html += f"""
            <tr style="color: #4CAF50;">
                <td><strong>Group Discount ({breakdown['group_discount_percentage']:.1f}%):</strong></td>
                <td>-${breakdown['group_discount_amount']:.2f}</td>
            </tr>
            <tr><td><strong>Subtotal:</strong></td><td>${breakdown['subtotal_after_group_discount']:.2f}</td></tr>
            """
        
        if breakdown['coupon_discount'] > 0:
            html += f"""
            <tr style="color: #4CAF50;">
                <td><strong>Coupon Discount:</strong></td>
                <td>-${breakdown['coupon_discount']:.2f}</td>
            </tr>
            """
        
        html += f"""
            <tr style="color: #FF9800;">
                <td><strong>Platform Fee ({breakdown['num_students']} × ${settings.platform_fee_per_student:.2f}):</strong></td>
                <td>+${breakdown['platform_fee']:.2f}</td>
            </tr>
        """
        
        if breakdown['tax_amount'] > 0:
            html += f"""
            <tr style="color: #2196F3;">
                <td><strong>Tax ({settings.tax_percentage:.1f}%):</strong></td>
                <td>+${breakdown['tax_amount']:.2f}</td>
            </tr>
            """
        
        html += f"""
            <tr style="border-top: 2px solid #333; font-size: 16px;">
                <td><strong>Final Amount (Student Pays):</strong></td>
                <td><strong>${breakdown['final_amount']:.2f}</strong></td>
            </tr>
            <tr><td><strong>Price per Student:</strong></td><td>${breakdown['price_per_student']:.2f}</td></tr>
        """
        
        if breakdown['total_savings'] > 0:
            html += f"""
            <tr style="color: #4CAF50; font-weight: bold;">
                <td><strong>Total Savings:</strong></td>
                <td>${breakdown['total_savings']:.2f}</td>
            </tr>
            """
        
        html += "</table>"
        return mark_safe(html)
    pricing_breakdown_display.short_description = 'Detailed Pricing Breakdown'
    
    def instructor_earnings_breakdown(self, obj):
        if not obj:
            return 'N/A'
        
        if obj.payment_status != 'completed' or obj.status != 'completed':
            return format_html('<span style="color: #999;">{}</span>', 'Earnings will be calculated when booking is completed')
        
        settings = PlatformSettings.get_settings()
        instructor_earnings = obj.get_instructor_earnings()
        platform_fees = obj.get_platform_fees()
        subtotal = obj.final_amount - platform_fees
        
        html = f"""
        <table style="width: 100%; border-collapse: collapse; background: #f9f9f9; padding: 10px;">
            <tr style="background: #e3f2fd;">
                <td colspan="2" style="padding: 8px; font-weight: bold; text-align: center;">Revenue Distribution</td>
            </tr>
            <tr>
                <td style="padding: 8px;"><strong>Student Payment:</strong></td>
                <td style="padding: 8px; text-align: right;">${obj.final_amount:.2f}</td>
            </tr>
            <tr style="color: #FF9800;">
                <td style="padding: 8px;"><strong>Platform Fee ({obj.num_students} students × ${settings.platform_fee_per_student:.2f}):</strong></td>
                <td style="padding: 8px; text-align: right;">-${platform_fees:.2f}</td>
            </tr>
            <tr style="border-top: 1px solid #ddd;">
                <td style="padding: 8px;"><strong>Subtotal (After Platform Fee):</strong></td>
                <td style="padding: 8px; text-align: right;">${subtotal:.2f}</td>
            </tr>
            <tr style="color: #4CAF50; background: #e8f5e9;">
                <td style="padding: 8px;"><strong>Instructor Share ({settings.instructor_share_percentage:.0f}%):</strong></td>
                <td style="padding: 8px; text-align: right; font-size: 18px; font-weight: bold;">${instructor_earnings:.2f}</td>
            </tr>
            <tr style="color: #2196F3;">
                <td style="padding: 8px;"><strong>Platform Revenue ({100 - settings.instructor_share_percentage:.0f}%):</strong></td>
                <td style="padding: 8px; text-align: right;">${subtotal - instructor_earnings:.2f}</td>
            </tr>
        </table>
        """
        return mark_safe(html)
    instructor_earnings_breakdown.short_description = 'Revenue Distribution Breakdown'
    
    def payment_status_badge(self, obj):
        if not obj:
            return 'N/A'
        
        colors = {
            'pending': '#FF9800',
            'processing': '#2196F3',
            'completed': '#4CAF50',
            'failed': '#F44336',
            'refunded': '#9C27B0'
        }
        return format_html(
            '<span style="background: {}; color: white; padding: 3px 8px; border-radius: 3px;">{}</span>',
            colors.get(obj.payment_status, '#999'), 
            obj.get_payment_status_display()
        )
    payment_status_badge.short_description = 'Payment'
    
    def status_badge(self, obj):
        if not obj:
            return 'N/A'
        
        colors = {
            'pending': '#FF9800',
            'confirmed': '#2196F3',
            'completed': '#4CAF50',
            'cancelled': '#F44336'
        }
        return format_html(
            '<span style="background: {}; color: white; padding: 3px 8px; border-radius: 3px;">{}</span>',
            colors.get(obj.status, '#999'), 
            obj.get_status_display()
        )
    status_badge.short_description = 'Status'
    
    @admin.action(description='Mark selected bookings as confirmed')
    def mark_confirmed(self, request, queryset):
        updated = queryset.update(status='confirmed')
        self.message_user(request, f'{updated} booking(s) confirmed.')
    
    @admin.action(description='Mark selected bookings as completed')
    def mark_completed(self, request, queryset):
        updated = queryset.update(status='completed')
        self.message_user(request, f'{updated} booking(s) completed.')
    
    @admin.action(description='Export selected bookings')
    def export_bookings(self, request, queryset):
        self.message_user(request, 'Export functionality to be implemented.')
