from django.contrib.auth.models import BaseUserManager
from django.db import models

class MyAccountManager(BaseUserManager):
    def create_user(self, email, password=None, first_name=None, last_name=None, **extra_fields):
        if not email:
            raise ValueError("Users must have an Email address")
        user = self.model(
                email=self.normalize_email(email),
                first_name=first_name,
                last_name=last_name,
                **extra_fields
            )

        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password, first_name=None, last_name=None, **extra_fields):
        extra_fields.setdefault('is_admin', True)
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('is_active', True)
        extra_fields.setdefault('is_verified', True)
        
        user = self.create_user(
                email=self.normalize_email(email),
                password=password,
                first_name=first_name,
                last_name=last_name,
                role='admin',
                **extra_fields
            )
        return user
