"""Persian names + digits for the admin, applied at the template layer.

REQUIREMENT 1 & 2: every model and app is shown under a plain, human Persian
name a school administrator would actually say — not the code name and not a
literal translation of Django's vocabulary. Doing it here (a filter over the
admin's app list) keeps it a pure presentation change: no database migration,
no model edits, so the labels appear the moment the page loads.
"""
from django import template
from django.urls import NoReverseMatch, reverse

register = template.Library()

# Keyed by model_name (lowercase, no spaces) -> the plural label a manager reads.
FA_MODELS = {
    # placement test building
    'placementtest': 'آزمون‌های تعیین سطح',
    'testresult': 'نتایج تعیین سطح',
    'readingpassage': 'متن‌های درک مطلب',
    'readingproblem': 'سوال‌های درک مطلب',
    'readinganswer': 'گزینه‌های درک مطلب',
    'writingproblem': 'موضوع‌های نوشتاری',
    'listeningpassage': 'فایل‌های شنیداری',
    'listeningproblem': 'سوال‌های شنیداری',
    'listeninganswer': 'گزینه‌های شنیداری',
    # classes & teaching
    'class': 'کلاس‌ها',
    'news': 'اطلاعیه‌های کلاس',
    'exam': 'آزمون‌های میان‌ترم و پایان‌ترم',
    'enrollment': 'دانش‌آموزان کلاس‌ها',
    'examresult': 'نتیجه آزمون‌ها',
    'grade': 'کارنامه‌ها',
    'attendance': 'حضور و غیاب',
    # partnering & payments
    'requestpartner': 'درخواست‌های هم‌تمرین',
    'partnergroup': 'گروه‌های هم‌تمرین',
    'payment': 'پرداخت‌ها',
    # accounts
    'user': 'همه کاربران',
    'teacher': 'مدرس‌ها',
    'student': 'دانش‌آموزها',
    'requestteaching': 'درخواست‌های تدریس',
    # django auth
    'group': 'گروه‌های دسترسی',
}

# Keyed by app_label -> plain Persian app name (backs up AppConfig.verbose_name,
# and covers Django's own 'auth' app which we can't set a verbose_name on).
FA_APPS = {
    'institution': 'مدیریت کلاس‌ها و آزمون‌ها',
    'accounts': 'کاربران و ثبت‌نام',
    'auth': 'سطوح دسترسی',
    'api': 'هوش مصنوعی تصحیح',
}

# REQUIREMENT 5: one-line "what is this section for" description per app.
FA_APP_DESC = {
    'institution': 'کلاس‌ها، ثبت‌نام‌ها، آزمون‌ها، نمرات و حضور و غیاب را از این بخش مدیریت کنید.',
    'accounts': 'دانش‌آموزان، مدرس‌ها و درخواست‌های تدریس را از این بخش مدیریت کنید.',
    'auth': 'گروه‌های دسترسی و سطح اختیارات کاربران. معمولاً نیازی به تغییر این بخش نیست.',
    'api': 'تنظیمات مربوط به تصحیح خودکار بخش نوشتاری با هوش مصنوعی.',
}

_LATIN_TO_FA = str.maketrans('0123456789', '۰۱۲۳۴۵۶۷۸۹')


def _model_key(model):
    """Accept an admin app_list model dict, an Options object, or a raw string."""
    if isinstance(model, dict):
        key = model.get('object_name') or model.get('name') or ''
    else:
        key = getattr(model, 'model_name', None) or getattr(model, 'object_name', None) or str(model)
    return key.lower().replace(' ', '')


@register.filter
def fa_model(model):
    """Plain-Persian plural name for a model (falls back to the given name)."""
    key = _model_key(model)
    if key in FA_MODELS:
        return FA_MODELS[key]
    if isinstance(model, dict):
        return model.get('name', key)
    return getattr(model, 'verbose_name_plural', key)


@register.filter
def fa_app(app):
    """Plain-Persian name for an app dict or app_label string."""
    label = app.get('app_label', '') if isinstance(app, dict) else str(app)
    if label.lower() in FA_APPS:
        return FA_APPS[label.lower()]
    return app.get('name', label) if isinstance(app, dict) else label


@register.filter
def fa_app_desc(app):
    """One-line Persian description of what an app section is for."""
    label = app.get('app_label', '') if isinstance(app, dict) else str(app)
    return FA_APP_DESC.get(label.lower(), '')


@register.simple_tag
def admin_url(model_name, action='changelist'):
    """Reverse an admin URL by model name, regardless of the app's label casing.

    The apps use capitalized labels ("Institution"/"Accounts"), so hardcoded
    lowercase URL names ('admin:institution_class_add') don't resolve; this looks
    the model up in the registry and builds the name with its real app_label.
    """
    from django.contrib import admin as dj_admin
    for model in dj_admin.site._registry:
        if model._meta.model_name == model_name:
            try:
                return reverse(f'admin:{model._meta.app_label}_{model_name}_{action}')
            except NoReverseMatch:
                return ''
    return ''


@register.filter
def fa_digits(value):
    """Render a value with Persian digits (۰۱۲۳…) instead of Latin ones."""
    return str(value).translate(_LATIN_TO_FA)


@register.simple_tag
def admin_add_url(opts):
    """Reverse the admin "add" URL for a model's Options (empty state buttons)."""
    try:
        return reverse(f'admin:{opts.app_label}_{opts.model_name}_add')
    except NoReverseMatch:
        return ''
