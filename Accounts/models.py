import logging

from django.contrib.auth.models import AbstractUser
from django.core.validators import RegexValidator
from django.db import models

from .sms import get_sms_client

logger = logging.getLogger(__name__)

phone_regex = RegexValidator(
    regex=r'^09[0-9]{9}$',
    message='شماره نامعتبر است.',
    code='invalid_format'
)

class User(AbstractUser):
    """Base user model for authentication"""
    USER_TYPE_CHOICES = [
        ('T', 'مدرس'),
        ('S', 'دانش‌آموز'),
    ]
    user_type = models.CharField(max_length=10, choices=USER_TYPE_CHOICES, default='S', verbose_name='نوع کاربر')
    username = models.CharField(max_length=11, validators=[phone_regex], unique=True, verbose_name='شماره موبایل')


    class Meta:
        verbose_name = 'کاربر'
        verbose_name_plural = 'همه کاربران'

    def get_full_name(self):
        return f'{self.first_name} {self.last_name}'

    def __str__(self):
        return f'{self.first_name} {self.last_name} {self.username}'


class Teacher(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='teacher_profile', verbose_name='کاربر')
    hourly_rate = models.DecimalField(max_digits=10, decimal_places=2, default=0, verbose_name='دستمزد ساعتی (تومان)')
    card_number = models.CharField(max_length=16, null=True, blank=True, verbose_name='شماره کارت بانکی')
    resume = models.FileField(upload_to='resumes/', verbose_name='فایل رزومه')

    class Meta:
        verbose_name = 'مدرس'
        verbose_name_plural = 'مدرس‌ها'

    def __str__(self):
        return f"{self.user.get_full_name() or self.user.username} (مدرس)"


class Student(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='student_profile', verbose_name='کاربر')
    placement_test = models.ForeignKey('Institution.PlacementTest', on_delete=models.SET_NULL, null=True, blank=True, verbose_name='آزمون تعیین سطح')
    current_level = models.CharField(null=True, blank=True, max_length=10, verbose_name='سطح فعلی')
    sub_level = models.PositiveIntegerField(default=1, verbose_name='ترم')

    class Meta:
        verbose_name = 'دانش‌آموز'
        verbose_name_plural = 'دانش‌آموزها'

    def __str__(self):
        return f"{self.user.get_full_name() or self.user.username} (دانش‌آموز)"


class RequestTeaching(models.Model):
    APPROVAL_CHOICES = [
        ('A', 'تائید شده'),
        ('P', 'در حال بررسی'),
        ('R', 'رد شده')
    ]
    student = models.ForeignKey(Student, on_delete=models.CASCADE, verbose_name='دانش‌آموز')
    request_date = models.DateTimeField(auto_now_add=True, verbose_name='تاریخ درخواست')
    resume = models.FileField(upload_to='resumes/', verbose_name='فایل رزومه')
    status = models.CharField(max_length=1, choices=APPROVAL_CHOICES, default='P', verbose_name='وضعیت')

    class Meta:
        verbose_name = 'درخواست تدریس'
        verbose_name_plural = 'درخواست‌های تدریس'


def approve_student_as_teacher(request_obj: RequestTeaching):
    """
    When an admin approves a teaching request, create a Teacher profile on the same user (if not exists).
    Idempotent: will not create duplicate Teacher profiles.
    """
    student = request_obj.student
    user = student.user

    user.user_type = 'T'
    user.save(update_fields=['user_type'])

    # Create teacher profile if absent
    Teacher.objects.get_or_create(user=user)

    # Notify the actual applicant (SMS failures must not block approval).
    try:
        get_sms_client().sms_send({
            'sender': '2000660110', 'receptor': user.username,
            'message': 'درخواست حق تدریس شما تایید شد.',
        })
    except Exception as exc:
        logger.error("Approval SMS failed for %s: %s", user.username, exc)

    return user

def reject_student_as_teacher(request_obj: RequestTeaching):

    student = request_obj.student
    user = student.user

    try:
        get_sms_client().sms_send({
            'sender': '2000660110', 'receptor': user.username,
            'message': 'آموزشگاه ما\nدرخواست حق تدریس شما رد شد.\nدر صورت وجود اعتراض با پشتیبانی تماس بگیرید.',
        })
    except Exception as exc:
        logger.error("Rejection SMS failed for %s: %s", user.username, exc)

    return user


