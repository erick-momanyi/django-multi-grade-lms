from django.contrib import admin
from .models import StudentProfile


@admin.register(StudentProfile)
class StudentProfileAdmin(admin.ModelAdmin):
    list_display = ['user', 'grade_level', 'parent']
    list_filter = ['grade_level']
    search_fields = ['user__first_name', 'user__last_name', 'user__email', 'parent__first_name', 'parent__last_name']
    fieldsets = (
        ('Student Information', {
            'fields': ('user', 'grade_level')
        }),
        ('Parent/Guardian', {
            'fields': ('parent',)
        }),
    )
