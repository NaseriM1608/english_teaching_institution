"""Jalali (Persian) calendar filters for user-facing dates.

All dates shown to users must be Jalali; storage stays Gregorian/UTC.
Load with {% load jalali %} and use |jdate or |jdatetime_full.
"""
import datetime as _dt

import jdatetime
from django import template
from django.utils import timezone

register = template.Library()


def _to_jalali(value):
    if value is None or value == '':
        return None
    if isinstance(value, _dt.datetime):
        if timezone.is_aware(value):
            value = timezone.localtime(value)
        return jdatetime.datetime.fromgregorian(datetime=value)
    if isinstance(value, _dt.date):
        return jdatetime.date.fromgregorian(date=value)
    return None


@register.filter
def jdate(value):
    """Date or datetime -> '23 تیر 1404'."""
    j = _to_jalali(value)
    if j is None:
        return ''
    return f"{j.day} {jdatetime.date.j_months_fa[j.month - 1]} {j.year}"


@register.filter
def jdatetime_full(value):
    """Datetime -> '23 تیر 1404، 14:30'."""
    j = _to_jalali(value)
    if j is None:
        return ''
    date_part = f"{j.day} {jdatetime.date.j_months_fa[j.month - 1]} {j.year}"
    if isinstance(j, jdatetime.datetime):
        return f"{date_part}، {j.hour:02d}:{j.minute:02d}"
    return date_part
