from django.contrib.auth.models import AbstractUser
from django.core.validators import RegexValidator
from django.db import models


phone_regex = RegexValidator(
    regex=r'^09[0-9]{9}$',
    message='شماره نامعتبر است.',
    code='invalid_format'
)

class User(AbstractUser):
    """Base user model for authentication"""
    USER_TYPE_CHOICES = [
        ('T', 'Teacher'),
        ('S', 'Student'),
    ]
    user_type = models.CharField(max_length=10, choices=USER_TYPE_CHOICES, default='S')
    username = models.CharField(max_length=11, validators=[phone_regex], unique=True)

    class Meta:
        verbose_name = 'User'
        verbose_name_plural = 'Users'

    def __str__(self):
        return f"{self.username} ({self.user_type})"


class Teacher(models.Model):
    """Teacher-specific data"""
    APPLICATION_CHOICES = [
        ('R', 'تایید نشده'),
        ('A', 'تایید شده')
    ]
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='teacher_profile')
    hourly_rate = models.FloatField(default=0)
    national_code = models.CharField(max_length=10, unique=True)
    card_number = models.CharField(max_length=16, null=True, blank=True)
    status = models.CharField(default=False, choices=APPLICATION_CHOICES, null=True, blank=True, max_length=1)
    resume = models.FileField(upload_to='resumes/')

    def __str__(self):
        return f"Teacher: {self.user.username}"


class Student(models.Model):
    """Student-specific data"""
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='student_profile')
    placement_test = models.ForeignKey('Institution.PlacementTest', on_delete=models.SET_NULL, null=True, blank=True)
    current_level = models.CharField(null=True, blank=True, max_length=10)
    partner = models.OneToOneField('self', on_delete=models.SET_NULL, null=True, blank=True)
    classroom = models.ForeignKey('Institution.Class', on_delete=models.SET_NULL, null=True, blank=True,
                                  related_name='students')

    def __str__(self):
        return f"Student: {self.user.username}"