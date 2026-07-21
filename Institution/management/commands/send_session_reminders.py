"""Send SMS reminders for today's class sessions and imminent exams.

Run from cron once a day (morning), e.g.:
    python manage.py send_session_reminders

Reminds:
  * enrolled students of every active class that meets TODAY
  * enrolled students of every exam scheduled in the next 24 hours
"""
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from Institution.models import Class, Enrollment, Exam
from Institution.notifications import send_sms

PY_WEEKDAY_TO_DAY = {
    5: 'saturday', 6: 'sunday', 0: 'monday', 1: 'tuesday',
    2: 'wednesday', 3: 'thursday', 4: 'friday',
}


class Command(BaseCommand):
    help = "SMS reminders for today's sessions and exams within 24h."

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true',
                            help='List who would be notified without sending.')

    def handle(self, *args, **options):
        dry = options['dry_run']
        now = timezone.localtime()
        today_key = PY_WEEKDAY_TO_DAY.get(now.weekday())
        sent = 0

        # --- today's class sessions ---
        for classroom in Class.objects.filter(is_active=True):
            if today_key not in (classroom.days or []):
                continue
            time_str = classroom.time.strftime('%H:%M')
            msg = f'یادآوری: کلاس {classroom.name} امروز ساعت {time_str} برگزار می‌شود.'
            for enr in Enrollment.objects.filter(classroom=classroom).select_related('student__user'):
                phone = enr.student.user.username
                if dry:
                    self.stdout.write(f'[session] {phone}: {msg}')
                elif send_sms(phone, msg):
                    sent += 1

        # --- exams within the next 24h ---
        window_end = now + timedelta(hours=24)
        for exam in Exam.objects.filter(is_active=True,
                                        scheduled_date__gte=now,
                                        scheduled_date__lte=window_end).select_related('classroom'):
            when = timezone.localtime(exam.scheduled_date).strftime('%Y/%m/%d %H:%M')
            msg = f'یادآوری آزمون {exam.name}: {when}. آماده باشید.'
            for enr in Enrollment.objects.filter(classroom=exam.classroom).select_related('student__user'):
                phone = enr.student.user.username
                if dry:
                    self.stdout.write(f'[exam] {phone}: {msg}')
                elif send_sms(phone, msg):
                    sent += 1

        self.stdout.write(self.style.SUCCESS(
            f'Reminders {"(dry-run) " if dry else ""}done. Sent: {sent}'))
