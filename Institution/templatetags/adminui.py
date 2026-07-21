# REQUIREMENT 4: real data for the dashboard stat cards on the admin index.
from django import template
from django.db.models import Q

from Accounts.models import Student
from Institution.models import Enrollment, Class, PartnerGroup

register = template.Library()


@register.simple_tag
def dashboard_stats():
    """Return live counts for the admin dashboard cards (read-only queries)."""
    return {
        'students_enrolled': Enrollment.objects.values('student').distinct().count(),
        'active_classes': Class.objects.filter(is_active=True).count(),
        'pending_placements': Student.objects.filter(
            Q(current_level__isnull=True) | Q(current_level='')
        ).count(),
        'upcoming_sessions': (
            Class.objects.filter(is_active=True).exclude(meeting_link='').exclude(meeting_link__isnull=True).count()
            + PartnerGroup.objects.exclude(meeting_link='').count()
        ),
    }
