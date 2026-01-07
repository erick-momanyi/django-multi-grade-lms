from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import Account, Favorite, AccountDeletionLog, SupportTicket


class AccountAdmin(UserAdmin):
    list_display = ['email', 'first_name', 'last_name', 'role', 'is_active', 'is_verified', 'created_at']
    list_filter = ['role', 'is_active', 'is_verified', 'is_admin', 'gender', 'created_at']
    search_fields = ['email', 'first_name', 'last_name', 'phone']
    readonly_fields = ['created_at', 'updated_at']
    
    fieldsets = (
        ('Account Credentials', {
            'fields': ('email', 'password')
        }),
        ('Personal Information', {
            'fields': ('first_name', 'last_name', 'other_names', 'gender', 'date_of_birth', 'phone', 'location')
        }),
        ('Profile', {
            'fields': ('profile_picture', 'bio', 'details')
        }),
        ('Role & Permissions', {
            'fields': ('role', 'is_active', 'is_verified', 'is_admin', 'is_staff', 'is_superuser')
        }),
        ('Security', {
            'fields': ('two_factor_enabled',)
        }),
        ('Notification Preferences', {
            'fields': ('email_session_reminders', 'email_payment_updates', 'email_new_messages', 
                      'email_promotions', 'sms_session_reminders', 'sms_urgent_updates'),
            'classes': ('collapse',)
        }),
        ('Subscription', {
            'fields': ('is_subscribed',)
        }),
        ('Metadata', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )
    
    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('email', 'first_name', 'last_name', 'role', 'password1', 'password2'),
        }),
    )
    
    ordering = ['-created_at']
    filter_horizontal = []


@admin.register(Favorite)
class FavoriteAdmin(admin.ModelAdmin):
    list_display = ['student', 'instructor', 'created_at']
    list_filter = ['created_at']
    search_fields = ['student__first_name', 'student__last_name', 'student__email', 
                    'instructor__first_name', 'instructor__last_name', 'instructor__email']
    readonly_fields = ['created_at']
    fieldsets = (
        ('Favorite Information', {
            'fields': ('student', 'instructor', 'created_at')
        }),
    )


@admin.register(AccountDeletionLog)
class AccountDeletionLogAdmin(admin.ModelAdmin):
    list_display = ['user_email', 'user_name', 'user_role', 'reason', 'deleted_at', 'account_age_days']
    list_filter = ['reason', 'user_role', 'deleted_at']
    search_fields = ['user_email', 'user_name', 'other_reason']
    readonly_fields = ['deleted_at', 'account_age_days']
    fieldsets = (
        ('User Information', {
            'fields': ('user_email', 'user_name', 'user_role')
        }),
        ('Deletion Details', {
            'fields': ('reason', 'other_reason', 'deleted_at')
        }),
        ('Account Statistics', {
            'fields': ('user_joined_date', 'total_sessions', 'total_spent', 'account_age_days'),
            'classes': ('collapse',)
        }),
    )


@admin.register(SupportTicket)
class SupportTicketAdmin(admin.ModelAdmin):
    list_display = ['ticket_id', 'user', 'subject', 'category', 'priority', 'status', 'created_at', 'responded_at']
    list_filter = ['status', 'priority', 'category', 'created_at']
    search_fields = ['ticket_id', 'user__email', 'user__first_name', 'user__last_name', 'subject', 'description']
    readonly_fields = ['ticket_id', 'created_at', 'updated_at', 'responded_at']
    fieldsets = (
        ('Ticket Information', {
            'fields': ('ticket_id', 'user', 'subject', 'description', 'attachment')
        }),
        ('Classification', {
            'fields': ('category', 'priority', 'status')
        }),
        ('Admin Response', {
            'fields': ('admin_response', 'responded_by', 'responded_at')
        }),
        ('Metadata', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )
    
    def save_model(self, request, obj, form, change):
        if obj.admin_response and not obj.responded_by:
            obj.responded_by = request.user
        super().save_model(request, obj, form, change)


admin.site.register(Account, AccountAdmin)
