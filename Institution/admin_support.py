"""Shared admin building blocks that make every page usable by a non-technical
manager. Imported by both Institution/admin.py and Accounts/admin.py.

  * REQUIREMENT 1: Persian labels on every form field.
  * REQUIREMENT 3: a short helper text under each non-obvious field, and a
    plain-language consequence on every delete page.
  * REQUIREMENT 5: a one-line "what is this page for" banner on every page.
  * REQUIREMENT 6: Persian, non-technical empty states (handled in the shared
    change_list template that these admins point at).
"""
from django.contrib import admin

# Field labels come from each model's Persian `verbose_name` (per-model, more
# specific than a shared dict). This module only adds the extra helper text that
# a verbose_name can't carry.

# --- Helper text under fields whose meaning a non-technical admin might guess wrong ---
FA_FIELD_HELP = {
    'level': 'سطح زبان بر اساس آزمون تعیین سطح؛ مثلاً A1 تا C2.',
    'sub_level': 'شماره ترم داخل همان سطح (مثلاً ۱، ۲، ۳).',
    'current_level': 'سطحی که دانش‌آموز پس از آزمون تعیین سطح در آن قرار گرفته است.',
    'capacity': 'بیشترین تعداد دانش‌آموزی که می‌توانند در این کلاس ثبت‌نام کنند.',
    'price': 'مبلغ شهریه به تومان. برای کلاس رایگان عدد ۰ را وارد کنید.',
    'days': 'روزهایی از هفته که این کلاس برگزار می‌شود را تیک بزنید.',
    'time': 'ساعت شروع کلاس در روزهای انتخاب‌شده. هر جلسه ۲ ساعت در نظر گرفته می‌شود.',
    'meeting_link': 'اگر خالی بگذارید، یک لینک جلسه آنلاین به‌صورت خودکار ساخته می‌شود.',
    'scheduled_date': 'زمانی که آزمون برای دانش‌آموزان باز می‌شود. آزمون تا پایان مدت تعیین‌شده در دسترس است.',
    'duration_minutes': 'مدت زمانی که دانش‌آموز برای پاسخ‌دادن فرصت دارد.',
    'exam_type': 'میان‌ترم یا پایان‌ترم. برای هر کلاس فقط یک آزمون از هر نوع می‌توان ساخت.',
    'is_correct': 'گزینه‌ای که پاسخ درست این سوال است را تیک بزنید.',
    'audio_file': 'فایل صوتی سوال‌های شنیداری (mp3).',
    'username': 'شماره موبایل ۱۱ رقمی که با ۰۹ شروع می‌شود؛ همین شماره نام ورود کاربر است.',
    'user_type': 'مدرس یا دانش‌آموز.',
    'hourly_rate': 'مبلغی که برای هر ساعت تدریس به این مدرس پرداخت می‌شود (تومان).',
    'card_number': 'شماره کارت ۱۶ رقمی برای واریز حق‌التدریس.',
    'price_free_note': '',
    'class_activity_grade': 'نمره‌ای که مدرس بابت فعالیت دانش‌آموز در کلاس می‌دهد (حداکثر ۱۰).',
    'teacher_extra_grade': 'نمره تشویقی اختیاری مدرس (حداکثر ۵).',
    'written_date': 'تاریخی که این اطلاعیه برای کلاس نمایش داده می‌شود.',
    'resume': 'فایل رزومه یا مدارک مدرس (PDF یا تصویر).',
}


def _apply_fa(field, name):
    """Add the Persian helper text for a field (its label comes from verbose_name)."""
    if field is None:
        return field
    if name in FA_FIELD_HELP and FA_FIELD_HELP[name]:
        field.help_text = FA_FIELD_HELP[name]
    return field


class GuidedAdmin(admin.ModelAdmin):
    """Base for every registered admin: Persian field labels/help + help banners
    + plain-language delete warnings, all rendered by the shared admin_help/* templates."""
    change_list_template = 'admin_help/change_list.html'
    change_form_template = 'admin_help/change_form.html'
    delete_confirmation_template = 'admin_help/delete_confirmation.html'
    delete_selected_confirmation_template = 'admin_help/delete_selected_confirmation.html'

    page_help = ''        # one-line "what is this page for" on the list page
    form_help = ''        # one-line help on the add/edit form
    delete_warning = ''   # plain-language real-world consequence of deleting

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        return _apply_fa(super().formfield_for_dbfield(db_field, request, **kwargs), db_field.name)

    def _ctx(self, extra, help_text):
        extra = dict(extra or {})
        extra.setdefault('page_help', help_text)
        extra.setdefault('delete_warning', self.delete_warning)
        return extra

    def changelist_view(self, request, extra_context=None):
        return super().changelist_view(request, self._ctx(extra_context, self.page_help))

    def add_view(self, request, form_url='', extra_context=None):
        return super().add_view(request, form_url, self._ctx(extra_context, self.form_help or self.page_help))

    def change_view(self, request, object_id, form_url='', extra_context=None):
        return super().change_view(request, object_id, form_url, self._ctx(extra_context, self.form_help or self.page_help))

    def delete_view(self, request, object_id, extra_context=None):
        return super().delete_view(request, object_id, self._ctx(extra_context, self.page_help))


class GuidedTabularInline(admin.TabularInline):
    def formfield_for_dbfield(self, db_field, request, **kwargs):
        return _apply_fa(super().formfield_for_dbfield(db_field, request, **kwargs), db_field.name)


class GuidedStackedInline(admin.StackedInline):
    def formfield_for_dbfield(self, db_field, request, **kwargs):
        return _apply_fa(super().formfield_for_dbfield(db_field, request, **kwargs), db_field.name)
