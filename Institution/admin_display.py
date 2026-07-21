"""Presentation helpers shared by every admin page.

Why this module exists: a non-technical manager must be able to read every
value at a glance, so all colored labels have to come from ONE place that is

  * on-palette   — only the site's "تخته و ماژیک" tokens (static/ds/ds.css);
                   never the rainbow blues/purples the stock admin drifted to,
  * high-contrast — every text/background pair below clears WCAG AA (>=4.5:1
                    for text, and the filled pills use white/ink on a dark/light
                    fill that also clears it), and
  * Persian       — Jalali dates with Persian digits, matching the public site.

Import the small functions here instead of hand-writing inline colors in
Institution/admin.py or Accounts/admin.py.
"""
import datetime as _dt

import jdatetime
from django.utils import timezone
from django.utils.html import format_html
from django.utils.safestring import mark_safe

# --- Palette: the exact tokens from static/ds/ds.css (single source of truth) --
PRIMARY = '#123F33'      # spruce
INK = '#0B241D'          # ink (deepest)
ACCENT = '#FFC53D'       # marker gold
ACCENT_INK = '#0B241D'   # text that sits on the gold
SUCCESS = '#1E7B41'
DANGER = '#B3261E'
WARNING = '#A96A00'      # the site's --warning token (borders / dark backgrounds)
# Warning as TEXT on a white row: the brand --warning (#A96A00) is only 4.42:1,
# a hair under AA, so on-white warning text uses this slightly deeper amber
# (~6:1) — same hue, just dark enough to clear 4.5:1.
WARNING_TEXT = '#8A5600'
TEXT = '#16211B'
MUTED = '#5C6B62'        # 5.4:1 on white — the darkest we allow for "subtle"
SAGE = '#9DB8AC'
SURFACE_2 = '#EDF2EE'
BORDER = '#DCE5DF'
WHITE = '#ffffff'
PALE = '#E9F0EC'         # pale spruce tint — the site's selected-option bg (ds.css)

_FA = str.maketrans('0123456789', '۰۱۲۳۴۵۶۷۸۹')


def fa_digits(value):
    """Latin digits -> Persian digits (۰۱۲۳…)."""
    return str(value).translate(_FA)


# ---------------------------------------------------------------- pills / badges
def pill(text, bg, fg, border=None):
    """A filled, rounded badge. Callers pass only palette colors (see above),
    each already checked to clear AA against its fill."""
    return format_html(
        '<span style="display:inline-block;background:{};color:{};border:1px solid {};'
        'padding:3px 12px;border-radius:999px;font-weight:700;font-size:12px;'
        'line-height:1.7;white-space:nowrap">{}</span>',
        bg, fg, border or bg, text,
    )


def muted(text):
    """Secondary text (e.g. an em-dash, "no data yet") — still 5.4:1 on white."""
    return format_html('<span style="color:{};font-weight:600">{}</span>', MUTED, text)


def dash():
    return muted('—')


# Level ramp A1->C2: pale -> sage -> green -> spruce -> ink -> gold. Brand-only
# (no blue/purple), and every pair below clears AA.
_LEVEL_STYLES = {
    'A1': (PALE, PRIMARY),
    'A2': (SAGE, INK),
    'B1': (SUCCESS, WHITE),
    'B2': (PRIMARY, WHITE),
    'C1': (INK, ACCENT),
    'C2': (ACCENT, ACCENT_INK),
}


def level_badge(level):
    """CEFR level (A1..C2) as an on-brand, high-contrast pill."""
    if not level:
        return dash()
    bg, fg = _LEVEL_STYLES.get(level, (SURFACE_2, TEXT))
    return pill(level, bg, fg)


def attention_pill(text):
    """A "needs attention / pending" pill. Uses the brand's designed marker-gold
    + ink pair (~11:1) instead of a mid-gold fill that white text can't clear."""
    return pill(text, ACCENT, ACCENT_INK)


def yes_no(flag, yes_label='فعال', no_label='غیرفعال'):
    """A boolean shown as an obvious green/grey pill rather than a bare tick."""
    if flag:
        return pill('✓ ' + yes_label, SUCCESS, WHITE)
    return pill('✗ ' + no_label, SURFACE_2, MUTED, border=BORDER)


def score_color(score):
    """Text color for a 0..100 score — palette only, all >=4.7:1 on white."""
    if score is None:
        return MUTED
    if score >= 90:
        return SUCCESS
    if score >= 80:
        return PRIMARY
    if score >= 70:
        return WARNING_TEXT
    return DANGER


def score_text(score, suffix=''):
    """A 0..100 score as bold, color-coded text (e.g. a percentage cell)."""
    if score is None:
        return dash()
    return format_html(
        '<strong style="color:{};font-size:14px">{}{}</strong>',
        score_color(score), fa_digits(f'{score:.1f}'), suffix,
    )


def small_score(score):
    """A compact per-skill score; blank scores read as a quiet dash."""
    if not score:
        return dash()
    return format_html('<span style="color:{};font-weight:700">{}</span>',
                       score_color(score), fa_digits(f'{score:.0f}'))


# ------------------------------------------------------------------------- dates
def _to_jalali(value):
    if value in (None, ''):
        return None
    if isinstance(value, _dt.datetime):
        if timezone.is_aware(value):
            value = timezone.localtime(value)
        return jdatetime.datetime.fromgregorian(datetime=value)
    if isinstance(value, _dt.date):
        return jdatetime.date.fromgregorian(date=value)
    return None


def jdate(value):
    """Gregorian date/datetime -> Jalali with Persian digits: '۲۳ تیر ۱۴۰۴'."""
    j = _to_jalali(value)
    if j is None:
        return dash()
    return format_html('{}', fa_digits(
        f'{j.day} {jdatetime.date.j_months_fa[j.month - 1]} {j.year}'))


def jdatetime_full(value):
    """Gregorian datetime -> Jalali date + time: '۲۳ تیر ۱۴۰۴، ۱۴:۳۰'."""
    j = _to_jalali(value)
    if j is None:
        return dash()
    text = f'{j.day} {jdatetime.date.j_months_fa[j.month - 1]} {j.year}'
    if isinstance(j, jdatetime.datetime):
        text += f'، {j.hour:02d}:{j.minute:02d}'
    return format_html('{}', fa_digits(text))


def jdate_range(start, end):
    """Two dates shown as a Jalali 'from / until' stack for a list cell."""
    return format_html('{}<br><small style="color:{}">تا {}</small>',
                       jdate(start), MUTED, jdate(end))


# ------------------------------------------------------------------ misc widgets
def day_chips(days, day_map):
    """Weekday codes -> a row of neutral, readable chips (was low-contrast blue)."""
    if not days:
        return dash()
    names = dict(day_map)
    chips = [
        format_html(
            '<span style="display:inline-block;background:{};color:{};border:1px solid {};'
            'padding:2px 9px;border-radius:999px;font-size:11px;font-weight:600;'
            'margin:2px">{}</span>',
            SURFACE_2, TEXT, BORDER, names.get(day, day))
        for day in days
    ]
    return mark_safe(''.join(chips))


def link_pill(url, label='لینک', icon='🔗'):
    """A meeting/URL link rendered as a quiet primary chip."""
    if not url:
        return muted('بدون لینک')
    return format_html(
        '<a href="{}" target="_blank" rel="noopener" '
        'style="color:{};font-weight:700;text-decoration:none">{} {}</a>',
        url, PRIMARY, icon, label)


def info_panel(title, rows):
    """A read-only summary card (class stats / grade breakdown) on the edit page.
    `rows` is a list of (label, value) or ('__hr__', None) for a divider."""
    body = [format_html(
        '<h3 style="font-family:Estedad,sans-serif;margin:0 0 12px;color:{}">{}</h3>',
        TEXT, title)]
    for label, value in rows:
        if label == '__hr__':
            body.append(format_html('<hr style="border:0;border-top:1px solid {};margin:12px 0">', BORDER))
        else:
            body.append(format_html(
                '<p style="margin:6px 0;color:{}"><strong style="color:{}">{}:</strong> {}</p>',
                TEXT, TEXT, label, value))
    return format_html(
        '<div style="background:{};border:1px solid {};border-radius:14px;padding:18px 20px">{}</div>',
        SURFACE_2, BORDER, mark_safe(''.join(body)))
