from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.utils.html import format_html
from .models import Account, Favorite, AccountDeletionLog, SupportTicket
from django.utils import timezone


@admin.register(Account)
class AccountAdmin(UserAdmin):
    list_display = ('email', 'get_full_name_display', 'role', 'phone', 
                    'display_avatar', 'is_verified', 'is_active', 'created_at')
    list_filter = ('role', 'is_admin', 'is_active', 'is_staff', 'is_verified', 
                   'gender', 'created_at')
    search_fields = ('email', 'first_name', 'last_name', 'phone')
    readonly_fields = ('created_at', 'updated_at', 'display_avatar', 'last_login')
    ordering = ('-created_at',)
    
    filter_horizontal = ()
    
    fieldsets = (
        ('Account Credentials', {
            'fields': ('email', 'password')
        }),
        ('Personal Information', {
            'fields': ('first_name', 'last_name', 'other_names', 'gender', 
                      'date_of_birth', 'phone', 'profile_picture', 'details')
        }),
        ('Role & Status', {
            'fields': ('role', 'is_verified', 'is_active', 'is_staff', 'is_admin', 'is_superuser')
        }),
        ('Important Dates', {
            'fields': ('created_at', 'updated_at', 'last_login'),
            'classes': ('collapse',)
        }),
        ('Avatar Preview', {
            'fields': ('display_avatar',)
        }),
    )
    
    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('email', 'password1', 'password2', 'first_name', 
                      'last_name', 'role', 'is_active', 'is_staff', 'is_admin'),
        }),
    )
    
    actions = ['verify_users', 'unverify_users']
    
    def get_full_name_display(self, obj):
        return obj.get_full_name
    get_full_name_display.short_description = 'Full Name'
    
    def display_avatar(self, obj):
        return format_html('<img src="{}" width="80" height="80" style="border-radius: 50%;" />', 
                          obj.get_avatar)
    display_avatar.short_description = 'Avatar'
    
    @admin.action(description='Verify selected users')
    def verify_users(self, request, queryset):
        updated = queryset.update(is_verified=True)
        self.message_user(request, f'{updated} user(s) verified successfully.')
    
    @admin.action(description='Unverify selected users')
    def unverify_users(self, request, queryset):
        updated = queryset.update(is_verified=False)
        self.message_user(request, f'{updated} user(s) unverified.')


@admin.register(Favorite)
class FavoriteAdmin(admin.ModelAdmin):
    list_display = ('student', 'instructor', 'created_at')
    list_filter = ('created_at',)
    search_fields = ('student__email', 'instructor__email')
    raw_id_fields = ('student', 'instructor')
    ordering = ('-created_at',)


@admin.register(AccountDeletionLog)
class AccountDeletionLogAdmin(admin.ModelAdmin):
    list_display = (
        'user_email', 'user_name', 'user_role_badge', 
        'reason_badge', 'account_age', 'total_sessions', 
        'total_spent_display', 'deleted_date'
    )
    list_filter = ('reason', 'user_role', 'deleted_at')
    search_fields = ('user_email', 'user_name', 'other_reason')
    readonly_fields = (
        'user_email', 'user_name', 'user_role', 'reason', 
        'other_reason', 'deleted_at', 'user_joined_date', 
        'total_sessions', 'total_spent', 'account_age_display'
    )
    date_hierarchy = 'deleted_at'
    
    fieldsets = (
        ('User Information', {
            'fields': ('user_email', 'user_name', 'user_role')
        }),
        ('Deletion Details', {
            'fields': ('reason', 'other_reason', 'deleted_at')
        }),
        ('Account Statistics', {
            'fields': (
                'user_joined_date', 'account_age_display', 
                'total_sessions', 'total_spent'
            )
        }),
    )
    
    def has_add_permission(self, request):
        """Prevent manual creation of deletion logs"""
        return False
    
    def has_change_permission(self, request, obj=None):
        """Make logs read-only"""
        return False
    
    def user_role_badge(self, obj):
        colors = {
            'student': '#2196F3',
            'instructor': '#4CAF50',
            'parent': '#FF9800',
            'admin': '#F44336'
        }
        return format_html(
            '<span style="background: {}; color: white; padding: 3px 8px; border-radius: 3px;">{}</span>',
            colors.get(obj.user_role, '#999'),
            obj.user_role.title()
        )
    user_role_badge.short_description = 'Role'
    
    def reason_badge(self, obj):
        colors = {
            'no_longer_using': '#9C27B0',
            'privacy_concerns': '#F44336',
            'too_many_notifications': '#FF9800',
            'poor_experience': '#E91E63',
            'other': '#607D8B'
        }
        return format_html(
            '<span style="background: {}; color: white; padding: 3px 8px; border-radius: 3px; font-size: 11px;">{}</span>',
            colors.get(obj.reason, '#999'),
            obj.get_reason_display()
        )
    reason_badge.short_description = 'Reason'
    
    def account_age(self, obj):
        days = obj.account_age_days
        if days == 0:
            return '-'
        if days < 30:
            return f"{days} days"
        elif days < 365:
            return f"{days // 30} months"
        else:
            years = days // 365
            months = (days % 365) // 30
            return f"{years}y {months}m"
    account_age.short_description = 'Account Age'
    
    def account_age_display(self, obj):
        return self.account_age(obj)
    account_age_display.short_description = 'Account Age'
    
    def total_spent_display(self, obj):
        return f"${obj.total_spent:,.2f}"
    total_spent_display.short_description = 'Total Spent'
    
    def deleted_date(self, obj):
        return obj.deleted_at.strftime('%Y-%m-%d %H:%M')
    deleted_date.short_description = 'Deleted At'

@admin.register(SupportTicket)
class SupportTicketAdmin(admin.ModelAdmin):
    list_display = (
        'ticket_id', 'user_info', 'subject_short', 
        'category_display', 'priority_badge', 'status_badge', 
        'has_response_icon', 'created_date'
    )
    list_filter = ('status', 'priority', 'category', 'created_at')
    search_fields = (
        'ticket_id', 'subject', 'description',
        'user__email', 'user__first_name', 'user__last_name'
    )
    readonly_fields = (
        'ticket_id', 'created_at', 'updated_at', 
        'responded_at', 'user_details_display'
    )
    raw_id_fields = ('user', 'responded_by')
    date_hierarchy = 'created_at'
    
    fieldsets = (
        ('Ticket Information', {
            'fields': (
                'ticket_id', 'user', 'user_details_display',
                'subject', 'description', 'attachment'
            )
        }),
        ('Classification', {
            'fields': ('category', 'priority', 'status')
        }),
        ('Admin Response', {
            'fields': ('admin_response', 'responded_by', 'responded_at'),
            'classes': ('collapse',)
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )
    
    actions = ['mark_as_in_progress', 'mark_as_closed', 'mark_as_opened']
    
    def user_info(self, obj):
        return f"{obj.user.get_full_name} ({obj.user.email})"
    user_info.short_description = 'User'
    
    def user_details_display(self, obj):
        return format_html(
            '<strong>Name:</strong> {}<br>'
            '<strong>Email:</strong> {}<br>'
            '<strong>Role:</strong> {}',
            obj.user.get_full_name,
            obj.user.email,
            obj.user.get_role_display()
        )
    user_details_display.short_description = 'User Details'
    
    def subject_short(self, obj):
        return obj.subject[:50] + '...' if len(obj.subject) > 50 else obj.subject
    subject_short.short_description = 'Subject'
    
    def category_display(self, obj):
        return obj.get_category_display()
    category_display.short_description = 'Category'
    
    def priority_badge(self, obj):
        colors = {
            'low': '#4CAF50',
            'medium': '#2196F3',
            'high': '#F44336'
        }
        return format_html(
            '<span style="background: {}; color: white; padding: 3px 8px; border-radius: 3px; font-weight: 600;">{}</span>',
            colors.get(obj.priority, '#999'),
            obj.get_priority_display().upper()
        )
    priority_badge.short_description = 'Priority'
    
    def status_badge(self, obj):
        colors = {
            'opened': '#9C27B0',
            'inprogress': '#FF9800',
            'closed': '#4CAF50'
        }
        return format_html(
            '<span style="background: {}; color: white; padding: 3px 8px; border-radius: 3px; font-weight: 600;">{}</span>',
            colors.get(obj.status, '#999'),
            obj.get_status_display().upper()
        )
    status_badge.short_description = 'Status'
    
    def has_response_icon(self, obj):
        if obj.has_response:
            return format_html(
                '<span style="color: #4CAF50; font-size: 18px; font-weight: bold;">✓</span>'
            )
        return format_html(
            '<span style="color: #F44336; font-size: 18px; font-weight: bold;">✗</span>'
        )
    has_response_icon.short_description = 'Responded'
    
    def created_date(self, obj):
        return obj.created_at.strftime('%Y-%m-%d %H:%M')
    created_date.short_description = 'Created'
    
    def mark_as_in_progress(self, request, queryset):
        updated = queryset.update(status='inprogress', updated_at=timezone.now())
        self.message_user(request, f'{updated} ticket(s) marked as In Progress.')
    mark_as_in_progress.short_description = 'Mark as In Progress'
    
    def mark_as_closed(self, request, queryset):
        for ticket in queryset:
            if not ticket.responded_by:
                ticket.responded_by = request.user
            ticket.status = 'closed'
            ticket.save()
        self.message_user(request, f'{queryset.count()} ticket(s) marked as Closed.')
    mark_as_closed.short_description = 'Mark as Closed'
    
    def mark_as_opened(self, request, queryset):
        updated = queryset.update(status='opened', updated_at=timezone.now())
        self.message_user(request, f'{updated} ticket(s) marked as Opened.')
    mark_as_opened.short_description = 'Mark as Opened'
    
    def save_model(self, request, obj, form, change):
        # Auto-assign responded_by when admin adds response
        if obj.admin_response and not obj.responded_by:
            obj.responded_by = request.user
            obj.responded_at = timezone.now()
        super().save_model(request, obj, form, change)
