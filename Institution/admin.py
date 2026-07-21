"""Django admin for the institution — built for a non-technical school manager.

  * Only the ~15 models a manager works with are registered (answer options,
    auto-created student answers, and wizard-built exam questions are edited via
    inlines or the class dashboard, never as standalone pages).
  * Every page carries a one-line Persian "what is this for" banner, Persian
    field labels with helper text, and plain-language delete warnings — all from
    the shared GuidedAdmin base + admin_help/* templates.
  * Every colored label, date and badge goes through Institution/admin_display.py
    so nothing off-palette (the old rainbow blues/purples) or low-contrast can
    creep back in, and every date is shown Jalali with Persian digits.
"""
from django.contrib import admin
from django.db.models import Q, Count
from django.urls import reverse
from django.utils.html import format_html

from . import admin_display as dd
from .forms import ClassAdminForm
from .admin_support import GuidedAdmin, GuidedTabularInline, GuidedStackedInline
from .models import (
    PlacementTest, TestResult, ReadingPassage, ReadingProblem, ReadingAnswer,
    WritingProblem, ListeningPassage, ListeningProblem, ListeningAnswer,
    Class, News, Exam, Enrollment, ExamResult, Grade, Attendance,
    RequestPartner, PartnerGroup, Payment,
)

# Persian branding for the whole admin.
admin.site.site_header = 'مدیریت آموزشگاه زبان'
admin.site.site_title = 'پنل مدیریت آموزشگاه'
admin.site.index_title = 'داشبورد مدیریت'


def _student_change_url(student):
    """Admin change-URL for a Student, using its real (capitalized) app_label.
    Hardcoding 'admin:accounts_student_change' does NOT resolve — the app label
    is 'Accounts', so build the name from the model's own _meta."""
    return reverse(
        f'admin:{student._meta.app_label}_{student._meta.model_name}_change',
        args=[student.id])


def _valid_mark(has_correct):
    """Small ✓ / warning pill telling the manager whether a question is usable."""
    if has_correct:
        return format_html('<span style="color:{};font-weight:700">✓</span>', dd.SUCCESS)
    return dd.pill('⚠ بدون پاسخ صحیح', dd.DANGER, dd.WHITE)


# =============================================================================
# Placement-test building (PlacementTest -> passages/problems -> answers)
# =============================================================================

class ReadingAnswerInline(GuidedTabularInline):
    model = ReadingAnswer
    extra = 4
    fields = ['answer', 'is_correct']
    verbose_name = 'گزینه'
    verbose_name_plural = 'گزینه‌های این سوال (پاسخ درست را تیک بزنید)'


class ReadingProblemInline(GuidedTabularInline):
    model = ReadingProblem
    extra = 1
    fields = ['problem']
    show_change_link = True  # click through to add this question's options
    verbose_name = 'سوال'
    verbose_name_plural = 'سوال‌های این متن (برای افزودن گزینه‌ها روی «تغییر» بزنید)'


class ListeningAnswerInline(GuidedTabularInline):
    model = ListeningAnswer
    extra = 4
    fields = ['answer', 'is_correct']
    verbose_name = 'گزینه'
    verbose_name_plural = 'گزینه‌های این سوال (پاسخ درست را تیک بزنید)'


class ListeningProblemInline(GuidedTabularInline):
    model = ListeningProblem
    extra = 1
    fields = ['problem']
    show_change_link = True
    verbose_name = 'سوال'
    verbose_name_plural = 'سوال‌های این فایل (برای افزودن گزینه‌ها روی «تغییر» بزنید)'


class ReadingPassageInline(GuidedStackedInline):
    model = ReadingPassage  # OneToOne with PlacementTest
    extra = 0
    fields = ['passage']
    show_change_link = True
    verbose_name = 'بخش خواندن'
    verbose_name_plural = 'بخش خواندن (درک مطلب) — برای افزودن سوال‌ها روی «تغییر» بزنید'


class ListeningPassageInline(GuidedStackedInline):
    model = ListeningPassage  # OneToOne with PlacementTest
    extra = 0
    fields = ['audio_file', 'title']
    show_change_link = True
    verbose_name = 'بخش شنیدن'
    verbose_name_plural = 'بخش شنیدن — برای افزودن سوال‌ها روی «تغییر» بزنید'


class WritingProblemInline(GuidedTabularInline):
    model = WritingProblem
    extra = 1
    fields = ['problem']
    verbose_name = 'موضوع نوشتاری'
    verbose_name_plural = 'بخش نوشتن (موضوع‌ها)'


@admin.register(PlacementTest)
class PlacementTestAdmin(GuidedAdmin):
    page_help = ('در این صفحه آزمون‌های تعیین سطح ساخته می‌شوند. هر آزمون شامل بخش خواندن، '
                 'شنیدن و نوشتن است که همه دانش‌آموزان تازه‌وارد می‌دهند.')
    form_help = 'ابتدا نام آزمون را وارد کنید، سپس بخش‌های خواندن، شنیدن و نوشتن را در پایین همین صفحه بسازید.'
    delete_warning = 'این آزمون تعیین سطح، همه سوال‌های آن و نتایج ثبت‌شده دانش‌آموزان برای آن برای همیشه حذف می‌شود.'

    list_display = ['name', 'is_active_badge', 'duration_display', 'total_takers', 'problem_summary', 'created_j']
    list_filter = ['is_active', 'created_at']
    search_fields = ['name']
    readonly_fields = ['created_at']
    inlines = [ReadingPassageInline, ListeningPassageInline, WritingProblemInline]

    fieldsets = (
        ('مشخصات آزمون', {
            'fields': ('name', 'is_active', 'duration_minutes', 'created_at'),
        }),
    )

    def is_active_badge(self, obj):
        return dd.yes_no(obj.is_active)

    is_active_badge.short_description = 'وضعیت'

    def duration_display(self, obj):
        return format_html('{} دقیقه', dd.fa_digits(obj.duration_minutes))

    duration_display.short_description = 'مدت زمان'

    def total_takers(self, obj):
        return format_html('<strong>{}</strong> نفر', dd.fa_digits(obj.results.count()))

    total_takers.short_description = 'شرکت‌کنندگان'

    def problem_summary(self, obj):
        reading = obj.reading_passage.reading_problems.count() if hasattr(obj, 'reading_passage') else 0
        listening = obj.listening_passage.listening_problems.count() if hasattr(obj, 'listening_passage') else 0
        writing = obj.writing_problems.count()
        return format_html('📝 {} سوال (خواندن {}، شنیدن {}، نوشتن {})',
                           dd.fa_digits(reading + listening + writing),
                           dd.fa_digits(reading), dd.fa_digits(listening), dd.fa_digits(writing))

    problem_summary.short_description = 'سوالات'

    def created_j(self, obj):
        return dd.jdate(obj.created_at)

    created_j.short_description = 'تاریخ ساخت'
    created_j.admin_order_field = 'created_at'


@admin.register(ReadingPassage)
class ReadingPassageAdmin(GuidedAdmin):
    page_help = 'متن‌های درک مطلب و سوال‌های چهارگزینه‌ای مربوط به هر متن را اینجا مدیریت کنید.'
    delete_warning = 'این متن و همه سوال‌ها و گزینه‌های آن حذف می‌شود.'
    list_display = ['placement_test', 'passage_preview', 'word_count', 'problem_count']
    search_fields = ['passage', 'placement_test__name']
    inlines = [ReadingProblemInline]

    def passage_preview(self, obj):
        return obj.passage[:100] + '...' if len(obj.passage) > 100 else obj.passage

    passage_preview.short_description = 'متن'

    def word_count(self, obj):
        return dd.fa_digits(len(obj.passage.split()))

    word_count.short_description = 'تعداد کلمات'

    def problem_count(self, obj):
        return dd.fa_digits(obj.reading_problems.count())

    problem_count.short_description = 'سوالات'


@admin.register(ReadingProblem)
class ReadingProblemAdmin(GuidedAdmin):
    page_help = 'سوال‌های درک مطلب و گزینه‌های آن‌ها. برای هر سوال حتماً یک گزینه را به‌عنوان پاسخ درست تیک بزنید.'
    delete_warning = 'این سوال و همه گزینه‌های آن حذف می‌شود.'
    list_display = ['row_no', 'problem_preview', 'placement_test', 'answer_count', 'has_correct_answer']
    list_filter = ['passage__placement_test']
    search_fields = ['problem']
    inlines = [ReadingAnswerInline]

    def row_no(self, obj):
        return dd.fa_digits(obj.id)

    row_no.short_description = 'شماره'
    row_no.admin_order_field = 'id'

    def problem_preview(self, obj):
        return obj.problem[:80] + '...' if len(obj.problem) > 80 else obj.problem

    problem_preview.short_description = 'سوال'

    def placement_test(self, obj):
        return obj.passage.placement_test

    placement_test.short_description = 'آزمون'

    def answer_count(self, obj):
        return dd.fa_digits(obj.answers.count())

    answer_count.short_description = 'گزینه‌ها'

    def has_correct_answer(self, obj):
        return _valid_mark(obj.answers.filter(is_correct=True).exists())

    has_correct_answer.short_description = 'معتبر؟'


@admin.register(WritingProblem)
class WritingProblemAdmin(GuidedAdmin):
    page_help = 'موضوع‌هایی که دانش‌آموز باید در بخش نوشتن آزمون تعیین سطح درباره آن‌ها متن بنویسد.'
    delete_warning = 'این موضوع نوشتاری حذف می‌شود.'
    list_display = ['row_no', 'problem_preview', 'placement_test', 'submission_count']
    list_filter = ['placement_test']
    search_fields = ['problem', 'placement_test__name']

    def row_no(self, obj):
        return dd.fa_digits(obj.id)

    row_no.short_description = 'شماره'
    row_no.admin_order_field = 'id'

    def problem_preview(self, obj):
        return obj.problem[:100] + '...' if len(obj.problem) > 100 else obj.problem

    problem_preview.short_description = 'موضوع نوشتاری'

    def submission_count(self, obj):
        return dd.fa_digits(obj.student_answers.count())

    submission_count.short_description = 'پاسخ‌ها'


@admin.register(ListeningPassage)
class ListeningPassageAdmin(GuidedAdmin):
    page_help = 'فایل‌های صوتی بخش شنیدن و سوال‌های مربوط به هر فایل را اینجا مدیریت کنید.'
    delete_warning = 'این فایل شنیداری و همه سوال‌ها و گزینه‌های آن حذف می‌شود.'
    list_display = ['title', 'placement_test', 'audio_file', 'problem_count']
    search_fields = ['title', 'placement_test__name']
    inlines = [ListeningProblemInline]

    def problem_count(self, obj):
        return dd.fa_digits(obj.listening_problems.count())

    problem_count.short_description = 'سوالات'


@admin.register(ListeningProblem)
class ListeningProblemAdmin(GuidedAdmin):
    page_help = 'سوال‌های شنیداری و گزینه‌های آن‌ها. برای هر سوال یک گزینه را به‌عنوان پاسخ درست تیک بزنید.'
    delete_warning = 'این سوال و همه گزینه‌های آن حذف می‌شود.'
    list_display = ['row_no', 'problem_preview', 'placement_test', 'answer_count', 'has_correct_answer']
    list_filter = ['listening_passage__placement_test']
    search_fields = ['problem']
    inlines = [ListeningAnswerInline]

    def row_no(self, obj):
        return dd.fa_digits(obj.id)

    row_no.short_description = 'شماره'
    row_no.admin_order_field = 'id'

    def problem_preview(self, obj):
        return obj.problem[:80] + '...' if len(obj.problem) > 80 else obj.problem

    problem_preview.short_description = 'سوال'

    def placement_test(self, obj):
        return obj.listening_passage.placement_test

    placement_test.short_description = 'آزمون'

    def answer_count(self, obj):
        return dd.fa_digits(obj.answers.count())

    answer_count.short_description = 'گزینه‌ها'

    def has_correct_answer(self, obj):
        return _valid_mark(obj.answers.filter(is_correct=True).exists())

    has_correct_answer.short_description = 'معتبر؟'


@admin.register(TestResult)
class TestResultAdmin(GuidedAdmin):
    page_help = 'نتیجه آزمون تعیین سطح دانش‌آموزان. این اطلاعات پس از آزمون به‌صورت خودکار ثبت می‌شود.'
    delete_warning = 'نتیجه آزمون تعیین سطح این دانش‌آموز و همه پاسخ‌های ثبت‌شده او حذف می‌شود.'
    list_display = ['student_name', 'placement_test', 'level_display', 'test_date_j']
    list_filter = ['test_date', 'placement_test']
    search_fields = ['student__user__username', 'student__user__first_name', 'student__user__last_name']
    readonly_fields = ['test_date']

    def student_name(self, obj):
        return obj.student.user.get_full_name() or obj.student.user.username

    student_name.short_description = 'دانش‌آموز'

    def level_display(self, obj):
        try:
            level = obj.calculate_level(obj.calculate_weighted_score())
        except Exception:
            level = None
        return dd.level_badge(level)

    level_display.short_description = 'سطح'

    def test_date_j(self, obj):
        return dd.jdate(obj.test_date)

    test_date_j.short_description = 'تاریخ آزمون'
    test_date_j.admin_order_field = 'test_date'


# =============================================================================
# Classes, enrollment, grading, attendance
# =============================================================================

class EnrollmentInline(GuidedTabularInline):
    model = Enrollment
    extra = 0
    fields = ['student', 'enrolled_at']
    readonly_fields = ['enrolled_at']
    show_change_link = True
    verbose_name = 'دانش‌آموز'
    verbose_name_plural = 'دانش‌آموزان ثبت‌نام‌شده در این کلاس'


class NewsInline(GuidedTabularInline):
    model = News
    extra = 0
    # written_date is required (no default); it must be in the form or an
    # announcement can never be added from here.
    fields = ['content', 'written_date']
    verbose_name = 'اطلاعیه'
    verbose_name_plural = 'اطلاعیه‌های این کلاس'


@admin.register(Class)
class ClassAdmin(GuidedAdmin):
    page_help = 'کلاس‌های آموزشگاه را اینجا می‌سازید و مدیریت می‌کنید — روزها، ساعت، ظرفیت، شهریه و مدرس.'
    form_help = 'همه فیلدها را پر کنید. روزهای کلاس را تیک بزنید و ساعت شروع را مشخص کنید؛ لینک کلاس آنلاین خودکار ساخته می‌شود.'
    delete_warning = 'این کلاس و همه ثبت‌نام‌ها، حضور و غیاب، آزمون‌ها، نمرات و اطلاعیه‌های مربوط به آن برای همیشه حذف می‌شود.'

    form = ClassAdminForm

    list_display = ['level_badge_col', 'name', 'teacher_name', 'days_display', 'date_range',
                    'enrollment_status', 'is_active_badge', 'meeting_link_status']
    list_filter = ['level', 'is_active', 'teacher', 'start_date']
    search_fields = ['teacher__user__username', 'name', 'level']
    readonly_fields = ['class_statistics']
    autocomplete_fields = ['teacher']

    fieldsets = (
        ('اطلاعات کلاس', {
            'fields': ('name', 'level', 'sub_level', 'teacher', 'capacity', 'price', 'is_active'),
            'classes': ('adminui-section',),
        }),
        ('زمان‌بندی', {
            'fields': ('start_date', 'end_date', 'exam_date', 'days', 'time', 'meeting_link'),
            'classes': ('adminui-section',),
        }),
        ('سایر', {
            'fields': ('syllabus', 'class_statistics'),
            'classes': ('adminui-section', 'collapse'),
        }),
    )

    inlines = [EnrollmentInline, NewsInline]

    def level_badge_col(self, obj):
        return dd.level_badge(obj.level)

    level_badge_col.short_description = 'سطح'
    level_badge_col.admin_order_field = 'level'

    def teacher_name(self, obj):
        teacher = obj.teacher
        name = teacher.user.get_full_name() or teacher.user.username
        url = reverse(f'admin:{teacher._meta.app_label}_{teacher._meta.model_name}_change', args=[teacher.id])
        return format_html('<a href="{}">{}</a>', url, name)

    teacher_name.short_description = 'مدرس'
    teacher_name.admin_order_field = 'teacher__user__username'

    def days_display(self, obj):
        return dd.day_chips(obj.days, obj.DAYS_OF_WEEK)

    days_display.short_description = 'روزها'

    def date_range(self, obj):
        return dd.jdate_range(obj.start_date, obj.end_date)

    date_range.short_description = 'بازه'

    def enrollment_status(self, obj):
        enrolled = obj.enrollments.count()
        capacity = obj.capacity
        percentage = (enrolled / capacity * 100) if capacity > 0 else 0
        if percentage >= 90:
            color, status = dd.DANGER, 'تکمیل'
        elif percentage >= 70:
            color, status = dd.WARNING_TEXT, 'رو به تکمیل'
        else:
            color, status = dd.SUCCESS, 'ظرفیت خالی'
        return format_html('<span style="color:{};font-weight:700">{}/{}</span><br><small style="color:{}">{}</small>',
                           color, dd.fa_digits(enrolled), dd.fa_digits(capacity), dd.MUTED, status)

    enrollment_status.short_description = 'ثبت‌نام'

    def is_active_badge(self, obj):
        return dd.yes_no(obj.is_active)

    is_active_badge.short_description = 'وضعیت'

    def meeting_link_status(self, obj):
        return dd.link_pill(obj.meeting_link)

    meeting_link_status.short_description = 'جلسه آنلاین'

    def class_statistics(self, obj):
        enrollments = obj.enrollments.all()
        if not enrollments:
            return dd.muted('هنوز دانش‌آموزی ثبت‌نام نکرده است.')
        total_attendance = obj.enrollments.aggregate(
            total=Count('attendance_records'),
            present=Count('attendance_records', filter=Q(attendance_records__status='P')))
        attendance_rate = 0
        if total_attendance['total']:
            attendance_rate = (total_attendance['present'] / total_attendance['total']) * 100
        # capacity can be 0 for a misconfigured class — never divide by it.
        capacity_pct = (enrollments.count() / obj.capacity * 100) if obj.capacity else 0
        return dd.info_panel('آمار کلاس', [
            ('تعداد دانش‌آموزان', dd.fa_digits(enrollments.count())),
            ('ظرفیت', dd.fa_digits(f'{enrollments.count()}/{obj.capacity} ({capacity_pct:.0f}٪)')),
            ('میانگین حضور', dd.fa_digits(f'{attendance_rate:.1f}٪')),
        ])

    class_statistics.short_description = 'آمار'


@admin.register(Enrollment)
class EnrollmentAdmin(GuidedAdmin):
    page_help = 'در این صفحه می‌بینید هر دانش‌آموز در کدام کلاس ثبت‌نام کرده و نمره و حضور او چگونه است.'
    form_help = 'دانش‌آموز و کلاس را انتخاب کنید تا او در آن کلاس ثبت‌نام شود.'
    delete_warning = 'ثبت‌نام این دانش‌آموز در این کلاس، همراه با کارنامه و حضور و غیاب او، حذف می‌شود.'

    list_display = ['student_name', 'classroom_display', 'enrolled_j', 'attendance_rate',
                    'final_grade_display', 'letter_grade_badge']
    list_filter = ['classroom__level', 'enrolled_at', 'classroom__teacher']
    search_fields = ['student__user__username', 'student__user__first_name', 'student__user__last_name',
                     'classroom__level']
    readonly_fields = ['enrolled_at', 'grade_details']

    fieldsets = (
        ('اطلاعات ثبت‌نام', {'fields': ('student', 'classroom', 'enrolled_at')}),
        ('کارنامه', {'fields': ('grade_details',), 'classes': ('collapse',)}),
    )

    def student_name(self, obj):
        name = obj.student.user.get_full_name() or obj.student.user.username
        url = _student_change_url(obj.student)
        return format_html('<a href="{}">{}</a>', url, name)

    student_name.short_description = 'دانش‌آموز'
    student_name.admin_order_field = 'student__user__username'

    def classroom_display(self, obj):
        return f"{obj.classroom.level} - {obj.classroom.teacher.user.username}"

    classroom_display.short_description = 'کلاس'
    classroom_display.admin_order_field = 'classroom__level'

    def enrolled_j(self, obj):
        return dd.jdate(obj.enrolled_at)

    enrolled_j.short_description = 'تاریخ ثبت‌نام'
    enrolled_j.admin_order_field = 'enrolled_at'

    def attendance_rate(self, obj):
        total = obj.attendance_records.count()
        if total == 0:
            return dd.muted('بدون داده')
        present = obj.attendance_records.filter(status='P').count()
        rate = (present / total) * 100
        color = dd.SUCCESS if rate >= 90 else dd.WARNING_TEXT if rate >= 75 else dd.DANGER
        return format_html('<span style="color:{};font-weight:700">{}٪</span> ({}/{})',
                           color, dd.fa_digits(f'{rate:.0f}'), dd.fa_digits(present), dd.fa_digits(total))

    attendance_rate.short_description = 'حضور'

    def final_grade_display(self, obj):
        return dd.score_text(obj.final_grade, suffix='٪')

    final_grade_display.short_description = 'نمره نهایی'

    def letter_grade_badge(self, obj):
        grade = obj.final_grade
        if grade is None:
            return dd.dash()
        if grade >= 90:
            letter, bg, fg = 'A', dd.SUCCESS, dd.WHITE
        elif grade >= 80:
            letter, bg, fg = 'B', dd.PRIMARY, dd.WHITE
        elif grade >= 70:
            letter, bg, fg = 'C', dd.ACCENT, dd.ACCENT_INK
        elif grade >= 60:
            letter, bg, fg = 'D', dd.SAGE, dd.INK
        else:
            letter, bg, fg = 'F', dd.DANGER, dd.WHITE
        return dd.pill(letter, bg, fg)

    letter_grade_badge.short_description = 'درجه'

    def grade_details(self, obj):
        rows = []
        midterm_result = obj.exam_results.filter(exam__exam_type='M').first()
        final_result = obj.exam_results.filter(exam__exam_type='F').first()
        if midterm_result and midterm_result.total_score is not None:
            m = midterm_result.total_score
            rows.append(('میان‌ترم', dd.fa_digits(f'{m:.1f}٪ (وزن ۴۰٪ = {m * 0.4:.1f})')))
        else:
            rows.append(('میان‌ترم', 'برگزار نشده'))
        if final_result and final_result.total_score is not None:
            f = final_result.total_score
            rows.append(('پایان‌ترم', dd.fa_digits(f'{f:.1f}٪ (وزن ۶۰٪ = {f * 0.6:.1f})')))
        else:
            rows.append(('پایان‌ترم', 'برگزار نشده'))
        grade = obj.final_grade
        rows.append(('__hr__', None))
        if grade is not None:
            status = 'قبول' if grade >= 60 else 'مردود'
            rows.append(('نمره نهایی', dd.fa_digits(f'{grade:.1f}٪ — {status}')))
        else:
            rows.append(('نمره نهایی', 'پس از برگزاری آزمون‌ها محاسبه می‌شود'))
        return dd.info_panel('جزئیات نمره', rows)

    grade_details.short_description = 'ریز نمرات'


@admin.register(Grade)
class GradeAdmin(GuidedAdmin):
    page_help = 'ریز نمرات دانش‌آموزان (خواندن، نوشتن، شنیدن، تستی، فعالیت کلاسی و نمره تشویقی).'
    delete_warning = 'کارنامه و ریز نمرات این دانش‌آموز حذف می‌شود.'
    list_display = ['student_name', 'classroom_display', 'listening_grade', 'writing_grade',
                    'reading_grade', 'mc_grade', 'class_activity_grade', 'teacher_extra_grade']
    list_filter = ['enrollment__classroom__level', 'enrollment__classroom__teacher']
    search_fields = ['enrollment__student__user__username', 'enrollment__student__user__first_name',
                     'enrollment__student__user__last_name']

    def student_name(self, obj):
        name = obj.enrollment.student.user.get_full_name() or obj.enrollment.student.user.username
        url = _student_change_url(obj.enrollment.student)
        return format_html('<a href="{}">{}</a>', url, name)

    student_name.short_description = 'دانش‌آموز'
    student_name.admin_order_field = 'enrollment__student__user__username'

    def classroom_display(self, obj):
        return f"{obj.enrollment.classroom.level} - {obj.enrollment.classroom.teacher.user.username}"

    classroom_display.short_description = 'کلاس'


@admin.register(Attendance)
class AttendanceAdmin(GuidedAdmin):
    page_help = 'حضور و غیاب دانش‌آموزان در جلسات کلاس. معمولاً مدرس این را از داشبورد کلاس ثبت می‌کند.'
    delete_warning = 'این رکورد حضور و غیاب حذف می‌شود.'
    list_display = ['student_name', 'classroom', 'date_j', 'status_badge', 'marked_by_display', 'marked_j']
    list_filter = ['status', 'date', 'enrollment__classroom__level', 'enrollment__classroom__teacher']
    search_fields = ['enrollment__student__user__username', 'enrollment__student__user__first_name',
                     'enrollment__student__user__last_name']
    readonly_fields = ['marked_at']

    def student_name(self, obj):
        name = obj.enrollment.student.user.get_full_name() or obj.enrollment.student.user.username
        url = _student_change_url(obj.enrollment.student)
        return format_html('<a href="{}">{}</a>', url, name)

    student_name.short_description = 'دانش‌آموز'
    student_name.admin_order_field = 'enrollment__student__user__username'

    def classroom(self, obj):
        return f"{obj.enrollment.classroom.level} - {obj.enrollment.classroom.teacher.user.username}"

    classroom.short_description = 'کلاس'
    classroom.admin_order_field = 'enrollment__classroom__level'

    def date_j(self, obj):
        return dd.jdate(obj.date)

    date_j.short_description = 'تاریخ'
    date_j.admin_order_field = 'date'

    def status_badge(self, obj):
        if obj.status == 'P':
            return dd.pill('حاضر', dd.SUCCESS, dd.WHITE)
        return dd.pill('غایب', dd.DANGER, dd.WHITE)

    status_badge.short_description = 'وضعیت'
    status_badge.admin_order_field = 'status'

    def marked_by_display(self, obj):
        if obj.marked_by:
            return obj.marked_by.user.get_full_name() or obj.marked_by.user.username
        return dd.muted('سیستم')

    marked_by_display.short_description = 'ثبت توسط'

    def marked_j(self, obj):
        return dd.jdatetime_full(obj.marked_at)

    marked_j.short_description = 'زمان ثبت'
    marked_j.admin_order_field = 'marked_at'


# =============================================================================
# Exams (built by the class-dashboard wizard; admin is for viewing/toggling)
# =============================================================================

@admin.register(Exam)
class ExamAdmin(GuidedAdmin):
    page_help = ('آزمون‌های میان‌ترم و پایان‌ترم کلاس‌ها. سوال‌های آزمون معمولاً از داشبورد کلاس ساخته می‌شوند؛ '
                 'اینجا می‌توانید زمان و فعال‌بودن آزمون را ببینید یا تغییر دهید.')
    delete_warning = 'این آزمون و همه سوال‌ها و نتایج ثبت‌شده دانش‌آموزان برای آن حذف می‌شود.'

    list_display = ['name', 'classroom', 'exam_type_badge', 'time_limit_display', 'is_active_badge',
                    'scheduled_j', 'problem_count']
    list_filter = ['exam_type', 'is_active', 'classroom__level']
    search_fields = ['name', 'classroom__level']
    readonly_fields = ['created_at']
    autocomplete_fields = ['classroom']

    fieldsets = (
        # classroom + scheduled_date are required with no default; the old
        # fieldsets omitted them, so "Add exam" could never be saved.
        ('اطلاعات آزمون', {'fields': ('classroom', 'name', 'exam_type', 'is_active')}),
        ('زمان‌بندی', {'fields': ('scheduled_date', 'duration_minutes', 'created_at')}),
    )

    def exam_type_badge(self, obj):
        # labels are now Persian (میان‌ترم/پایان‌ترم) at the model level.
        bg = dd.PRIMARY if obj.exam_type == 'M' else dd.SUCCESS
        return dd.pill(obj.get_exam_type_display(), bg, dd.WHITE)

    exam_type_badge.short_description = 'نوع'
    exam_type_badge.admin_order_field = 'exam_type'

    def is_active_badge(self, obj):
        return dd.yes_no(obj.is_active)

    is_active_badge.short_description = 'وضعیت'

    def time_limit_display(self, obj):
        return format_html('{} دقیقه', dd.fa_digits(obj.duration_minutes)) if obj.duration_minutes else dd.muted('بدون محدودیت')

    time_limit_display.short_description = 'مدت'

    def scheduled_j(self, obj):
        return dd.jdatetime_full(obj.scheduled_date)

    scheduled_j.short_description = 'زمان برگزاری'
    scheduled_j.admin_order_field = 'scheduled_date'

    def problem_count(self, obj):
        mc = obj.mc_problems.count()
        reading = obj.reading_passage.reading_problems.count() if hasattr(obj, 'reading_passage') else 0
        listening = obj.listening_passage.listening_problems.count() if hasattr(obj, 'listening_passage') else 0
        writing = 1 if hasattr(obj, 'writing_problem') else 0
        total = mc + reading + listening + writing
        return format_html('<strong>{}</strong> سوال (تستی {}، خواندن {}، شنیدن {}، نوشتن {})',
                           dd.fa_digits(total), dd.fa_digits(mc), dd.fa_digits(reading),
                           dd.fa_digits(listening), dd.fa_digits(writing))

    problem_count.short_description = 'سوالات'


@admin.register(ExamResult)
class ExamResultAdmin(GuidedAdmin):
    page_help = 'نتیجه و نمره آزمون‌های میان‌ترم و پایان‌ترم دانش‌آموزان.'
    delete_warning = 'نتیجه و همه پاسخ‌های ثبت‌شده این دانش‌آموز برای این آزمون حذف می‌شود.'
    list_display = ['student_name', 'exam_name', 'exam_type_badge', 'exam_date_j', 'mc_display', 'reading_display',
                    'listening_display', 'writing_display', 'total_display', 'graded_status']
    list_filter = ['exam__exam_type', 'exam__classroom__level', 'is_graded', 'exam_date']
    search_fields = ['enrollment__student__user__username', 'exam__name']
    readonly_fields = ['exam_date']

    fieldsets = (
        ('اطلاعات آزمون', {'fields': ('enrollment', 'exam', 'exam_date')}),
        ('نمرات (۰ تا ۱۰۰)', {
            'fields': ('student_mc_score', 'student_reading_score', 'student_listening_score',
                       'student_writing_score', 'total_score')}),
        ('وضعیت', {'fields': ('is_graded',)}),
    )

    def student_name(self, obj):
        return obj.enrollment.student.user.get_full_name() or obj.enrollment.student.user.username

    student_name.short_description = 'دانش‌آموز'
    student_name.admin_order_field = 'enrollment__student__user__username'

    def exam_name(self, obj):
        return obj.exam.name

    exam_name.short_description = 'آزمون'
    exam_name.admin_order_field = 'exam__name'

    def exam_type_badge(self, obj):
        bg = dd.PRIMARY if obj.exam.exam_type == 'M' else dd.SUCCESS
        return dd.pill(obj.exam.get_exam_type_display(), bg, dd.WHITE)

    exam_type_badge.short_description = 'نوع'

    def exam_date_j(self, obj):
        return dd.jdatetime_full(obj.exam_date)

    exam_date_j.short_description = 'تاریخ آزمون'
    exam_date_j.admin_order_field = 'exam_date'

    def mc_display(self, obj):
        return dd.small_score(obj.student_mc_score)

    mc_display.short_description = 'تستی'

    def reading_display(self, obj):
        return dd.small_score(obj.student_reading_score)

    reading_display.short_description = 'خواندن'

    def listening_display(self, obj):
        return dd.small_score(obj.student_listening_score)

    listening_display.short_description = 'شنیدن'

    def writing_display(self, obj):
        return dd.small_score(obj.student_writing_score)

    writing_display.short_description = 'نوشتن'

    def total_display(self, obj):
        return dd.score_text(obj.total_score, suffix='٪')

    total_display.short_description = 'مجموع'

    def graded_status(self, obj):
        if obj.is_graded:
            return dd.pill('✓ تصحیح شده', dd.SUCCESS, dd.WHITE)
        return dd.attention_pill('در انتظار')

    graded_status.short_description = 'وضعیت'


# =============================================================================
# Partnering and payments
# =============================================================================

@admin.register(RequestPartner)
class RequestPartnerAdmin(GuidedAdmin):
    page_help = 'درخواست‌های دانش‌آموزان برای پیداکردن هم‌تمرین. سیستم به‌صورت خودکار افراد هم‌سطح را به هم معرفی می‌کند.'
    delete_warning = 'این درخواست هم‌تمرین حذف می‌شود.'
    list_display = ['student_name', 'status_badge', 'schedule_display', 'time_range']
    list_filter = ['status', 'monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday']
    search_fields = ['student__user__username', 'student__user__first_name', 'student__user__last_name']

    def student_name(self, obj):
        if obj.student:
            name = obj.student.user.get_full_name() or obj.student.user.username
            url = _student_change_url(obj.student)
            return format_html('<a href="{}">{}</a>', url, name)
        return dd.muted('بدون دانش‌آموز')

    student_name.short_description = 'دانش‌آموز'

    def status_badge(self, obj):
        styles = {'P': (dd.ACCENT, dd.ACCENT_INK), 'A': (dd.SUCCESS, dd.WHITE), 'C': (dd.DANGER, dd.WHITE)}
        bg, fg = styles.get(obj.status, (dd.SURFACE_2, dd.MUTED))
        return dd.pill(obj.get_status_display(), bg, fg)

    status_badge.short_description = 'وضعیت'
    status_badge.admin_order_field = 'status'

    def schedule_display(self, obj):
        names = [('monday', 'دوشنبه'), ('tuesday', 'سه‌شنبه'), ('wednesday', 'چهارشنبه'),
                 ('thursday', 'پنج‌شنبه'), ('friday', 'جمعه'), ('saturday', 'شنبه'), ('sunday', 'یکشنبه')]
        days = [fa for key, fa in names if getattr(obj, key)]
        return '، '.join(days) if days else dd.muted('هیچ')

    schedule_display.short_description = 'روزها'

    def time_range(self, obj):
        return dd.fa_digits(f"{obj.start_time} - {obj.end_time}")

    time_range.short_description = 'ساعت'


@admin.register(PartnerGroup)
class PartnerGroupAdmin(GuidedAdmin):
    page_help = 'گروه‌های هم‌تمرینی که به هم معرفی شده‌اند و لینک جلسه گفتگوی آن‌ها.'
    delete_warning = 'این گروه هم‌تمرین حذف می‌شود؛ دو دانش‌آموز دیگر هم‌تمرین نخواهند داشت.'
    list_display = ['partner_display', 'level_badge_col', 'meeting_link_status', 'created_j']
    list_filter = ['level', 'created_at']
    search_fields = ['student1__user__username', 'student2__user__username',
                     'student1__user__first_name', 'student2__user__first_name']
    readonly_fields = ['created_at']

    def partner_display(self, obj):
        return format_html('<strong>{}</strong> ↔ <strong>{}</strong>',
                           obj.student1.user.get_full_name() or obj.student1.user.username,
                           obj.student2.user.get_full_name() or obj.student2.user.username)

    partner_display.short_description = 'هم‌تمرین‌ها'

    def level_badge_col(self, obj):
        return dd.level_badge(obj.level)

    level_badge_col.short_description = 'سطح'
    level_badge_col.admin_order_field = 'level'

    def meeting_link_status(self, obj):
        return dd.link_pill(obj.meeting_link)

    meeting_link_status.short_description = 'جلسه'

    def created_j(self, obj):
        return dd.jdate(obj.created_at)

    created_j.short_description = 'تاریخ ایجاد'
    created_j.admin_order_field = 'created_at'


@admin.register(Payment)
class PaymentAdmin(GuidedAdmin):
    page_help = 'پرداخت‌های شهریه دانش‌آموزان. پرداخت موفق باعث ثبت‌نام خودکار در کلاس می‌شود.'
    delete_warning = 'این سابقه پرداخت حذف می‌شود.'
    list_display = ['student_name', 'classroom', 'amount_display', 'status_badge', 'tracking_code', 'created_j', 'paid_j']
    list_filter = ['status', 'gateway', 'created_at']
    search_fields = ['student__user__username', 'authority', 'ref_id']
    readonly_fields = ['created_at', 'paid_at', 'authority', 'ref_id']

    def student_name(self, obj):
        return obj.student.user.get_full_name() or obj.student.user.username

    student_name.short_description = 'دانش‌آموز'
    student_name.admin_order_field = 'student__user__username'

    def classroom(self, obj):
        return obj.classroom.name if obj.classroom else dd.muted('—')

    classroom.short_description = 'کلاس'

    def amount_display(self, obj):
        return format_html('{} تومان', dd.fa_digits(f'{obj.amount:,}'))

    amount_display.short_description = 'مبلغ'
    amount_display.admin_order_field = 'amount'

    def status_badge(self, obj):
        styles = {'S': (dd.SUCCESS, dd.WHITE), 'P': (dd.ACCENT, dd.ACCENT_INK), 'F': (dd.DANGER, dd.WHITE)}
        bg, fg = styles.get(obj.status, (dd.SURFACE_2, dd.MUTED))
        return dd.pill(obj.get_status_display(), bg, fg)

    status_badge.short_description = 'وضعیت'
    status_badge.admin_order_field = 'status'

    def tracking_code(self, obj):
        # ref_id is a Latin settlement code; show as-is, or a quiet dash.
        return format_html('<span class="ltr">{}</span>', obj.ref_id) if obj.ref_id else dd.dash()

    tracking_code.short_description = 'کد پیگیری'

    def created_j(self, obj):
        return dd.jdatetime_full(obj.created_at)

    created_j.short_description = 'تاریخ ایجاد'
    created_j.admin_order_field = 'created_at'

    def paid_j(self, obj):
        return dd.jdatetime_full(obj.paid_at)

    paid_j.short_description = 'تاریخ پرداخت'
    paid_j.admin_order_field = 'paid_at'
