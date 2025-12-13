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
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='teacher_profile')
    hourly_rate = models.FloatField(default=0)
    card_number = models.CharField(max_length=16, null=True, blank=True)
    resume = models.FileField(upload_to='resumes/')

    def __str__(self):
        return f"Teacher: {self.user.username}"


class Student(models.Model):
    """Student-specific data"""
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='student_profile')
    placement_test = models.ForeignKey('Institution.PlacementTest', on_delete=models.SET_NULL, null=True, blank=True)
    current_level = models.CharField(null=True, blank=True, max_length=10)
    classroom = models.ForeignKey('Institution.Class', on_delete=models.SET_NULL, null=True, blank=True,
                                  related_name='students')

    def __str__(self):
        return f"Student: {self.user.username}"


class RequestTeaching(models.Model):
    APPROVAL_CHOICES = [
        ('A', 'تائید شده'),
        ('P', 'در حال بررسی'),
        ('R', 'رد شده')
    ]
    student = models.ForeignKey(Student, on_delete=models.CASCADE)
    request_date = models.DateTimeField(auto_now_add=True)
    resume = models.FileField(upload_to='resumes/')
    status = models.CharField(max_length=1, choices=APPROVAL_CHOICES, default='P')


def approve_student_as_teacher(request_obj: RequestTeaching):
    """
    When an admin approves a teaching request, create a Teacher profile on the same user (if not exists).
    Idempotent: will not create duplicate Teacher profiles.
    """
    student = request_obj.student
    user = student.user

    user.user_type = 'T'
    user.save(update_fields=['is_active', 'user_type'])

    # Create teacher profile if absent
    Teacher.objects.get_or_create(user=user)

    return user


