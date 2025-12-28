# apps/students/admin.py

from django.contrib import admin
from django.utils.html import format_html
from django.utils import timezone
from .models import StudentProfile


@admin.register(StudentProfile)
class StudentProfileAdmin(admin.ModelAdmin):
    list_display = (
        'student_name', 'student_email', 'grade_level_badge', 
        'parent_name', 'created_date'
    )
    list_filter = ('grade_level',)
    search_fields = (
        'user__email', 'user__first_name', 'user__last_name',
        'parent__email', 'parent__first_name', 'parent__last_name'
    )
    raw_id_fields = ('user', 'parent')
    
    fieldsets = (
        ('Student Information', {
            'fields': ('user', 'grade_level')
        }),
        ('Parent/Guardian', {
            'fields': ('parent',)
        }),
    )
    
    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "parent":
            kwargs["queryset"] = db_field.related_model.objects.filter(role='parent')
        return super().formfield_for_foreignkey(db_field, request, **kwargs)
    
    def student_name(self, obj):
        return obj.user.get_full_name
    student_name.short_description = 'Student'
    
    def student_email(self, obj):
        return obj.user.email
    student_email.short_description = 'Email'
    
    def grade_level_badge(self, obj):
        colors = {
            'kiddies': '#FF9800',
            'middle_school': '#2196F3',
            'high_school': '#4CAF50',
            'graduate': '#9C27B0',
            'professional': '#F44336'
        }
        return format_html(
            '<span style="background: {}; color: white; padding: 3px 8px; border-radius: 3px;">{}</span>',
            colors.get(obj.grade_level, '#999'), obj.get_grade_level_display()
        )
    grade_level_badge.short_description = 'Grade Level'
    
    def parent_name(self, obj):
        return obj.parent.get_full_name if obj.parent else '-'
    parent_name.short_description = 'Parent/Guardian'
    
    def created_date(self, obj):
        return obj.user.created_at.strftime('%Y-%m-%d')
    created_date.short_description = 'Created'