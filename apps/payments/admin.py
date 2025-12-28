# apps/payments/admin.py

from django.contrib import admin
from django.utils.html import format_html
from .models import Payment


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = (
        'payment_id', 'student_name', 'session_title', 'amount_display',
        'status_badge', 'payment_method', 'paid_date', 'created_date'
    )
    list_filter = ('status', 'payment_method', 'created_at', 'paid_at')
    search_fields = (
        'transaction_id', 'student__email', 'student__first_name',
        'student__last_name', 'session__title'
    )
    raw_id_fields = ('session', 'student')
    date_hierarchy = 'created_at'
    actions = ['mark_completed', 'mark_failed']
    readonly_fields = ('created_at', 'updated_at')
    
    fieldsets = (
        ('Payment Information', {
            'fields': ('session', 'student', 'amount', 'status')
        }),
        ('Transaction Details', {
            'fields': ('transaction_id', 'payment_method', 'paid_at')
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )
    
    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "student":
            kwargs["queryset"] = db_field.related_model.objects.filter(role='student')
        return super().formfield_for_foreignkey(db_field, request, **kwargs)
    
    def payment_id(self, obj):
        return f"#{obj.id}"
    payment_id.short_description = 'ID'
    
    def student_name(self, obj):
        return obj.student.get_full_name
    student_name.short_description = 'Student'
    
    def session_title(self, obj):
        return obj.session.title[:40] + '...' if len(obj.session.title) > 40 else obj.session.title
    session_title.short_description = 'Session'
    
    def amount_display(self, obj):
        return format_html('<strong>${}</strong>', obj.amount)
    amount_display.short_description = 'Amount'
    
    def status_badge(self, obj):
        colors = {
            'pending': '#FF9800',
            'completed': '#4CAF50',
            'failed': '#F44336',
            'refunded': '#9C27B0'
        }
        return format_html(
            '<span style="background: {}; color: white; padding: 3px 8px; border-radius: 3px;">{}</span>',
            colors.get(obj.status, '#999'), obj.get_status_display()
        )
    status_badge.short_description = 'Status'
    
    def paid_date(self, obj):
        return obj.paid_at.strftime('%Y-%m-%d %H:%M') if obj.paid_at else '-'
    paid_date.short_description = 'Paid At'
    
    def created_date(self, obj):
        return obj.created_at.strftime('%Y-%m-%d')
    created_date.short_description = 'Created'
    
    @admin.action(description='Mark selected payments as completed')
    def mark_completed(self, request, queryset):
        from django.utils import timezone
        updated = queryset.update(status='completed', paid_at=timezone.now())
        self.message_user(request, f'{updated} payment(s) marked as completed.')
    
    @admin.action(description='Mark selected payments as failed')
    def mark_failed(self, request, queryset):
        updated = queryset.update(status='failed')
        self.message_user(request, f'{updated} payment(s) marked as failed.')
