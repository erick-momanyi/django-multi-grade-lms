import uuid
from django.db import models
from django.utils import timezone
from apps.users.models import Account


class StudentProfile(models.Model):
    GRADE_LEVEL_CHOICES = [
        ('kiddies', 'Kiddies'),
        ('middle_school', 'Middle School'),
        ('high_school', 'High School'),
        ('graduate', 'Graduate'),
        ('professional', 'Professional'),
    ]
    
    user = models.OneToOneField(Account, on_delete=models.CASCADE, related_name='student_profile')
    grade_level = models.CharField(max_length=50, choices=GRADE_LEVEL_CHOICES)
    parent = models.ForeignKey(
        Account, 
        on_delete=models.SET_NULL, 
        null=True, 
        blank=True, 
        related_name='children', 
        limit_choices_to={'role': 'parent'}
    )
    
    class Meta:
        verbose_name = 'Student Profile'
        verbose_name_plural = 'Student Profiles'
    
    def __str__(self):
        return f"{self.user.get_full_name()} - {self.get_grade_level_display()}"
