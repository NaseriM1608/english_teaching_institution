from django.contrib import admin
from django.db.models import Q, Count
from django.urls import reverse
from django.utils.html import format_html
from django.utils.safestring import mark_safe

from .models import *


class AnswerInline(admin.TabularInline):
    model = Answer
    extra = 1
    fields = ['answer', 'is_correct']

    def get_extra(self, request, obj=None, **kwargs):
        return 1 if obj else 4


class ReadingProblemInline(admin.TabularInline):
    model = ReadingProblem
    extra = 1
    fields = ['problem']


class ReadingAnswerInline(admin.TabularInline):
    model = ReadingAnswer
    extra = 1
    fields = ['answer', 'is_correct']


class McProblemInline(admin.TabularInline):
    model = MultipleChoiceProblem
    extra = 1
    fields = ['problem']
    show_change_link = True


class ListeningProblemInline(admin.TabularInline):
    model = ListeningProblem
    extra = 1
    fields = ['problem']



class ListeningAnswerInline(admin.TabularInline):
    model = ListeningAnswer
    extra = 1
    fields = ['answer', 'is_correct']



@admin.register(PlacementTest)
class PlacementTestAdmin(admin.ModelAdmin):
    list_display = ['name', 'is_active_badge', 'created_at', 'total_takers', 'avg_score', 'problem_summary']
    list_filter = ['created_at', 'is_active']
    search_fields = ['name']
    readonly_fields = ['created_at', 'statistics_summary']
    date_hierarchy = 'created_at'

    fieldsets = (
        ('Test Information', {
            'fields': ('name', 'is_active', 'created_at')
        }),
        ('Statistics', {
            'fields': ('statistics_summary',),
            'classes': ('collapse',)
        }),
    )

    inlines = [McProblemInline]

    def is_active_badge(self, obj):
        if obj.is_active:
            return format_html('<span style="color: green; font-weight: bold;">✓ Active</span>')
        return format_html('<span style="color: gray;">✗ Inactive</span>')

    is_active_badge.short_description = 'Status'

    def total_takers(self, obj):
        count = obj.results.count()
        return format_html('<strong>{}</strong> students', count)

    total_takers.short_description = 'Total Takers'

    def avg_score(self, obj):
        results = obj.results.all()
        if not results:
            return format_html('<span style="color: gray;">No data</span>')

        total = sum(r.calculate_weighted_score() for r in results)
        avg = total / len(results)
        color = 'green' if avg >= 70 else 'orange' if avg >= 50 else 'red'
        return format_html('<span style="color: {}; font-weight: bold;">{:.1f}%</span>', color, avg)

    avg_score.short_description = 'Avg Score'

    def problem_summary(self, obj):
        mc = obj.mc_problems.count()
        reading = obj.reading_passage.reading_problems.count() if hasattr(obj, 'reading_passage') else 0
        listening = obj.listening_passage.listening_problems.count() if hasattr(obj, 'listening_passage') else 0
        return format_html(
            '<span title="MC: {}, Reading: {}, Listening: {}, Writing: 1">📝 {} total</span>',
            mc, reading, listening, mc + reading + listening + 1
        )

    problem_summary.short_description = 'Problems'

    def statistics_summary(self, obj):
        results = obj.results.all()
        if not results:
            return format_html('<p style="color: gray;">No test results yet.</p>')

        # Level distribution
        levels = {}
        for result in results:
            level = result.calculated_level or 'N/A'
            levels[level] = levels.get(level, 0) + 1

        html = '<div style="background: #f5f5f5; padding: 15px; border-radius: 5px;">'
        html += '<h3 style="margin-top: 0;">Test Statistics</h3>'
        html += f'<p><strong>Total Students:</strong> {len(results)}</p>'
        html += '<p><strong>Level Distribution:</strong></p><ul>'
        for level, count in sorted(levels.items()):
            html += f'<li>{level}: {count} students</li>'
        html += '</ul></div>'

        return mark_safe(html)

    statistics_summary.short_description = 'Statistics'


@admin.register(TestResult)
class TestResultAdmin(admin.ModelAdmin):
    list_display = ['student_name', 'placement_test', 'test_date', 'calculated_level_badge',
                    'mc_display', 'reading_display', 'writing_display', 'listening_display',
                    'weighted_score_display']
    list_filter = ['calculated_level', 'test_date', 'placement_test']
    search_fields = ['student__user__username', 'student__user__first_name', 'student__user__last_name']
    readonly_fields = ['test_date', 'mc_score', 'reading_score', 'writing_score', 'listening_score',
                       'weighted_score_display', 'score_breakdown']
    date_hierarchy = 'test_date'

    fieldsets = (
        ('Student & Test', {
            'fields': ('student', 'placement_test', 'test_date')
        }),
        ('Calculated Scores', {
            'fields': ('student_mc_score', 'student_reading_score', 'student_writing_score',
                       'student_listening_score', 'calculated_level')
        }),
        ('Score Analysis', {
            'fields': ('weighted_score_display', 'score_breakdown'),
            'classes': ('collapse',)
        }),
    )

    def student_name(self, obj):
        name = obj.student.user.get_full_name() or obj.student.user.username
        url = reverse('admin:accounts_student_change', args=[obj.student.id])
        return format_html('<a href="{}">{}</a>', url, name)

    student_name.short_description = 'Student'
    student_name.admin_order_field = 'student__user__username'

    def calculated_level_badge(self, obj):
        level = obj.calculated_level or 'N/A'
        colors = {
            'C1': 'darkgreen', 'B2': 'green', 'B1': 'blue',
            'A2': 'orange', 'A1': 'red', 'N/A': 'gray'
        }
        color = colors.get(level, 'gray')
        return format_html(
            '<span style="background: {}; color: white; padding: 4px 12px; border-radius: 3px; font-weight: bold;">{}</span>',
            color, level
        )

    calculated_level_badge.short_description = 'Level'
    calculated_level_badge.admin_order_field = 'calculated_level'

    def mc_display(self, obj):
        return format_html('{}/{}', obj.mc_score, obj.mc_count)

    mc_display.short_description = 'MC'

    def reading_display(self, obj):
        return format_html('{}/{}', obj.reading_score, obj.reading_count)

    reading_display.short_description = 'Reading'

    def writing_display(self, obj):
        score = obj.writing_score
        color = 'green' if score >= 80 else 'orange' if score >= 60 else 'red'
        return format_html('<span style="color: {};">{:.0f}/100</span>', color, score)

    writing_display.short_description = 'Writing'

    def listening_display(self, obj):
        return format_html('{}/{}', obj.listening_score, obj.listening_count)

    listening_display.short_description = 'Listening'

    def weighted_score_display(self, obj):
        score = obj.calculate_weighted_score()
        color = 'green' if score >= 70 else 'orange' if score >= 50 else 'red'
        return format_html('<strong style="color: {}; font-size: 16px;">{:.1f}%</strong>', color, score)

    weighted_score_display.short_description = 'Weighted Score'

    def score_breakdown(self, obj):
        mc_pct = (obj.mc_score / obj.mc_count * 100) if obj.mc_count > 0 else 0
        reading_pct = (obj.reading_score / obj.reading_count * 100) if obj.reading_count > 0 else 0
        writing_pct = obj.writing_score
        listening_pct = (obj.listening_score / obj.listening_count * 100) if obj.listening_count > 0 else 0

        html = '<div style="background: #f5f5f5; padding: 15px; border-radius: 5px;">'
        html += '<h3 style="margin-top: 0;">Score Breakdown</h3>'
        html += f'<p><strong>Writing (40%):</strong> {writing_pct:.1f}% = {writing_pct * 0.4:.1f} points</p>'
        html += f'<p><strong>Reading (35%):</strong> {reading_pct:.1f}% = {reading_pct * 0.35:.1f} points</p>'
        html += f'<p><strong>MC (25%):</strong> {mc_pct:.1f}% = {mc_pct * 0.25:.1f} points</p>'
        html += f'<p><strong>Listening (Info):</strong> {listening_pct:.1f}%</p>'
        html += f'<hr><p><strong>Final Weighted Score:</strong> {obj.calculate_weighted_score():.1f}%</p>'
        html += '</div>'
        return mark_safe(html)

    score_breakdown.short_description = 'Breakdown'


@admin.register(MultipleChoiceProblem)
class MultipleChoiceProblemsAdmin(admin.ModelAdmin):
    list_display = ['id', 'problem_preview', 'placement_test', 'answer_count', 'has_correct_answer']
    list_filter = ['placement_test']
    search_fields = ['problem']
    inlines = [AnswerInline]

    def problem_preview(self, obj):
        return obj.problem[:80] + '...' if len(obj.problem) > 80 else obj.problem

    problem_preview.short_description = 'Problem'

    def answer_count(self, obj):
        return obj.answers.count()

    answer_count.short_description = 'Answers'

    def has_correct_answer(self, obj):
        has_correct = obj.answers.filter(is_correct=True).exists()
        if has_correct:
            return format_html('<span style="color: green;">✓</span>')
        return format_html('<span style="color: red; font-weight: bold;">⚠ No correct answer!</span>')

    has_correct_answer.short_description = 'Valid?'


@admin.register(Answer)
class AnswersAdmin(admin.ModelAdmin):
    list_display = ['answer_preview', 'problem_preview', 'is_correct_badge', 'placement_test']
    list_filter = ['is_correct', 'problem__placement_test']
    search_fields = ['answer', 'problem__problem']

    def answer_preview(self, obj):
        return obj.answer[:60] + '...' if len(obj.answer) > 60 else obj.answer

    answer_preview.short_description = 'Answer'

    def problem_preview(self, obj):
        return obj.problem.problem[:50] + '...'

    problem_preview.short_description = 'Problem'

    def is_correct_badge(self, obj):
        if obj.is_correct:
            return format_html('<span style="color: green; font-weight: bold; font-size: 16px;">✓</span>')
        return format_html('<span style="color: gray;">✗</span>')

    is_correct_badge.short_description = 'Correct?'

    def placement_test(self, obj):
        return obj.problem.placement_test

    placement_test.short_description = 'Test'


@admin.register(ReadingPassage)
class ReadingPassageAdmin(admin.ModelAdmin):
    list_display = ['placement_test', 'passage_preview', 'word_count', 'problem_count']
    search_fields = ['passage', 'placement_test__name']
    inlines = [ReadingProblemInline]

    def passage_preview(self, obj):
        return obj.passage[:100] + '...' if len(obj.passage) > 100 else obj.passage

    passage_preview.short_description = 'Passage'

    def word_count(self, obj):
        return len(obj.passage.split())

    word_count.short_description = 'Words'

    def problem_count(self, obj):
        return obj.reading_problems.count()

    problem_count.short_description = 'Problems'


@admin.register(ReadingProblem)
class ReadingProblemAdmin(admin.ModelAdmin):
    list_display = ['id', 'problem_preview', 'placement_test', 'answer_count', 'has_correct_answer']
    list_filter = ['passage__placement_test']
    search_fields = ['problem']
    inlines = [ReadingAnswerInline]

    def problem_preview(self, obj):
        return obj.problem[:80] + '...' if len(obj.problem) > 80 else obj.problem

    problem_preview.short_description = 'Problem'

    def placement_test(self, obj):
        return obj.passage.placement_test

    placement_test.short_description = 'Test'

    def answer_count(self, obj):
        return obj.answers.count()

    answer_count.short_description = 'Answers'

    def has_correct_answer(self, obj):
        has_correct = obj.answers.filter(is_correct=True).exists()
        if has_correct:
            return format_html('<span style="color: green;">✓</span>')
        return format_html('<span style="color: red; font-weight: bold;">⚠ No correct answer!</span>')

    has_correct_answer.short_description = 'Valid?'


@admin.register(ReadingAnswer)
class ReadingAnswerAdmin(admin.ModelAdmin):
    list_display = ['answer_preview', 'problem_preview', 'is_correct_badge']
    list_filter = ['is_correct', 'reading_problem__passage__placement_test']
    search_fields = ['answer', 'reading_problem__problem']

    def answer_preview(self, obj):
        return obj.answer[:60] + '...' if len(obj.answer) > 60 else obj.answer

    answer_preview.short_description = 'Answer'

    def problem_preview(self, obj):
        return obj.reading_problem.problem[:50] + '...'

    problem_preview.short_description = 'Problem'

    def is_correct_badge(self, obj):
        if obj.is_correct:
            return format_html('<span style="color: green; font-weight: bold; font-size: 16px;">✓</span>')
        return format_html('<span style="color: gray;">✗</span>')

    is_correct_badge.short_description = 'Correct?'


@admin.register(ReadingStudentAnswer)
class ReadingStudentAnswerAdmin(admin.ModelAdmin):
    list_display = ['student_name', 'problem_preview', 'selected_answer_preview', 'correct_badge', 'test_date']
    list_filter = ['is_correct', 'test_result__placement_test']
    search_fields = ['test_result__student__user__username', 'reading_problem__problem']
    date_hierarchy = 'test_result__test_date'

    def student_name(self, obj):
        return obj.test_result.student.user.username

    student_name.short_description = 'Student'

    def problem_preview(self, obj):
        return obj.reading_problem.problem[:50] + '...'

    problem_preview.short_description = 'Problem'

    def selected_answer_preview(self, obj):
        return obj.selected_answer.answer[:50] + '...'

    selected_answer_preview.short_description = 'Selected Answer'

    def correct_badge(self, obj):
        if obj.is_correct:
            return format_html('<span style="color: green; font-weight: bold; font-size: 16px;">✓</span>')
        return format_html('<span style="color: red; font-weight: bold; font-size: 16px;">✗</span>')

    correct_badge.short_description = 'Result'

    def test_date(self, obj):
        return obj.test_result.test_date

    test_date.short_description = 'Date'


@admin.register(WritingProblem)
class WritingProblemAdmin(admin.ModelAdmin):
    list_display = ['id', 'problem_preview', 'placement_test', 'word_count', 'submission_count']
    search_fields = ['problem', 'placement_test__name']

    def problem_preview(self, obj):
        return obj.problem[:100] + '...' if len(obj.problem) > 100 else obj.problem

    problem_preview.short_description = 'Writing Prompt'

    def word_count(self, obj):
        return len(obj.problem.split())

    word_count.short_description = 'Prompt Length'

    def submission_count(self, obj):
        return obj.student_answers.count()

    submission_count.short_description = 'Submissions'


@admin.register(WritingStudentAnswer)
class WritingStudentAnswerAdmin(admin.ModelAdmin):
    list_display = ['student_name', 'test_date', 'ai_score_badge', 'word_count', 'has_feedback']
    list_filter = ['test_result__placement_test', 'test_result__test_date']
    search_fields = ['test_result__student__user__username', 'writing_answer']
    readonly_fields = ['word_count', 'test_date', 'answer_preview']

    fieldsets = (
        ('Student Info', {
            'fields': ('test_result', 'writing_problem', 'test_date')
        }),
        ('Answer', {
            'fields': ('writing_answer', 'word_count', 'answer_preview')
        }),
        ('AI Grading', {
            'fields': ('ai_score', 'ai_feedback')
        }),
    )

    def student_name(self, obj):
        return obj.test_result.student.user.username

    student_name.short_description = 'Student'

    def test_date(self, obj):
        return obj.test_result.test_date

    test_date.short_description = 'Date'

    def ai_score_badge(self, obj):
        if obj.ai_score is None:
            return format_html('<span style="color: gray;">Not graded</span>')
        color = 'green' if obj.ai_score >= 80 else 'orange' if obj.ai_score >= 60 else 'red'
        return format_html('<strong style="color: {}; font-size: 14px;">{}/100</strong>', color, obj.ai_score)

    ai_score_badge.short_description = 'AI Score'

    def word_count(self, obj):
        return len(obj.writing_answer.split())

    word_count.short_description = 'Words'

    def has_feedback(self, obj):
        if obj.ai_feedback:
            return format_html('<span style="color: green;">✓</span>')
        return format_html('<span style="color: gray;">-</span>')

    has_feedback.short_description = 'Feedback?'

    def answer_preview(self, obj):
        preview = obj.writing_answer[:300] + '...' if len(obj.writing_answer) > 300 else obj.writing_answer
        return format_html('<div style="background: #f5f5f5; padding: 10px; border-radius: 5px;">{}</div>', preview)

    answer_preview.short_description = 'Answer Preview'


@admin.register(ListeningPassage)
class ListeningPassageAdmin(admin.ModelAdmin):
    list_display = ['id', 'title', 'placement_test', 'audio_file', 'problem_count']
    search_fields = ['title', 'placement_test__name']
    inlines = [ListeningProblemInline]

    def problem_count(self, obj):
        return obj.listening_problems.count()

    problem_count.short_description = 'Problems'


@admin.register(ListeningProblem)
class ListeningProblemAdmin(admin.ModelAdmin):
    list_display = ['id', 'problem_preview', 'placement_test', 'answer_count', 'has_correct_answer']
    list_filter = ['listening_passage__placement_test']
    search_fields = ['problem']
    inlines = [ListeningAnswerInline]

    def problem_preview(self, obj):
        return obj.problem[:80] + '...' if len(obj.problem) > 80 else obj.problem

    problem_preview.short_description = 'Problem'

    def placement_test(self, obj):
        return obj.listening_passage.placement_test

    placement_test.short_description = 'Test'

    def answer_count(self, obj):
        return obj.answers.count()

    answer_count.short_description = 'Answers'

    def has_correct_answer(self, obj):
        has_correct = obj.answers.filter(is_correct=True).exists()
        if has_correct:
            return format_html('<span style="color: green;">✓</span>')
        return format_html('<span style="color: red; font-weight: bold;">⚠ No correct answer!</span>')

    has_correct_answer.short_description = 'Valid?'


@admin.register(ListeningAnswer)
class ListeningAnswerAdmin(admin.ModelAdmin):
    list_display = ['id', 'answer_preview', 'problem_preview', 'is_correct_badge']
    list_filter = ['is_correct', 'listening_problem__listening_passage__placement_test']
    search_fields = ['answer']

    def answer_preview(self, obj):
        return obj.answer[:60] + '...' if len(obj.answer) > 60 else obj.answer

    answer_preview.short_description = 'Answer'

    def problem_preview(self, obj):
        return obj.listening_problem.problem[:50] + '...'

    problem_preview.short_description = 'Problem'

    def is_correct_badge(self, obj):
        if obj.is_correct:
            return format_html('<span style="color: green; font-weight: bold; font-size: 16px;">✓</span>')
        return format_html('<span style="color: gray;">✗</span>')

    is_correct_badge.short_description = 'Correct?'


@admin.register(ListeningStudentAnswer)
class ListeningStudentAnswerAdmin(admin.ModelAdmin):
    list_display = ['student_name', 'problem_preview', 'selected_answer_preview', 'correct_badge', 'test_date']
    list_filter = ['is_correct', 'test_result__placement_test']
    search_fields = ['test_result__student__user__username']
    date_hierarchy = 'test_result__test_date'

    def student_name(self, obj):
        return obj.test_result.student.user.username

    student_name.short_description = 'Student'

    def problem_preview(self, obj):
        return obj.listening_problem.problem[:50] + '...'

    problem_preview.short_description = 'Problem'

    def selected_answer_preview(self, obj):
        return obj.selected_answer.answer[:50] + '...'

    selected_answer_preview.short_description = 'Selected Answer'

    def correct_badge(self, obj):
        if obj.is_correct:
            return format_html('<span style="color: green; font-weight: bold; font-size: 16px;">✓</span>')
        return format_html('<span style="color: red; font-weight: bold; font-size: 16px;">✗</span>')

    correct_badge.short_description = 'Result'

    def test_date(self, obj):
        return obj.test_result.test_date

    test_date.short_description = 'Date'

class ExamMCProblemInline(admin.TabularInline):
    model = ExamMCProblem
    extra = 1
    fields = ['order', 'problem']
    ordering = ['order']


class ExamReadingPassageInline(admin.TabularInline):
    model = ExamReadingPassage
    extra = 1
    fields = ['passage']


class ExamListeningPassageInline(admin.TabularInline):
    model = ExamListeningPassage
    extra = 1
    fields = ['audio_file', 'title']


@admin.register(Exam)
class ExamAdmin(admin.ModelAdmin):
    list_display = ['name', 'exam_type', 'time_limit_display', 'is_active', 'created_at', 'problem_count']
    list_filter = ['exam_type', 'is_active', 'created_at']
    search_fields = ['name']
    readonly_fields = ['created_at']
    date_hierarchy = 'created_at'

    fieldsets = (
        ('Exam Information', {
            'fields': ('name', 'exam_type', 'is_active')
        }),
        ('Settings', {
            'fields': ('duration_minutes', 'created_at')
        }),
    )

    inlines = [ExamMCProblemInline, ExamReadingPassageInline, ExamListeningPassageInline]

    def time_limit_display(self, obj):
        if obj.duration_minutes:
            return f"{obj.duration_minutes} minutes"
        return "No limit"

    time_limit_display.short_description = 'Time Limit'

    def problem_count(self, obj):
        mc = obj.mc_problems.count()
        reading = obj.reading_passage.reading_problems.count() if hasattr(obj, 'reading_passage') else 0
        listening = obj.listening_passage.listening_problems.count() if hasattr(obj, 'listening_passage') else 0
        total = mc + reading + listening + 1  # +1 for writing
        return format_html('<strong>{}</strong> problems (MC: {}, R: {}, L: {}, W: 1)',
                           total, mc, reading, listening)

    problem_count.short_description = 'Problems'


# ==========================================
# EXAM RESULT ADMIN
# ==========================================

@admin.register(ExamResult)
class ExamResultAdmin(admin.ModelAdmin):
    list_display = ['student_name', 'exam_name', 'exam_type', 'exam_date', 'mc_display', 'reading_display',
                    'listening_display', 'writing_display', 'total_display', 'graded_status']
    list_filter = ['exam__exam_type', 'exam__classroom__level', 'is_graded', 'exam_date']
    search_fields = ['enrollment__student__user__username', 'exam__name']
    readonly_fields = ['exam_date', 'mc_score', 'reading_score', 'listening_score', 'writing_score']
    date_hierarchy = 'exam_date'

    fieldsets = (
        ('Exam Information', {
            'fields': ('enrollment', 'exam', 'exam_date')
        }),
        ('Scores (0-100)', {
            'fields': ('student_mc_score', 'student_reading_score', 'student_listening_score', 'student_writing_score',
                       'total_score')
        }),
        ('Grading', {
            'fields': ('is_graded',)
        }),
    )

    def student_name(self, obj):
        return obj.enrollment.student.user.get_full_name() or obj.enrollment.student.user.username

    student_name.short_description = 'Student'
    student_name.admin_order_field = 'enrollment__student__user__username'

    def exam_name(self, obj):
        return obj.exam.name

    exam_name.short_description = 'Exam'
    exam_name.admin_order_field = 'exam__name'

    def exam_type(self, obj):
        color = 'blue' if obj.exam.exam_type == 'MIDTERM' else 'green'
        return format_html('<span style="color: {}; font-weight: bold;">{}</span>',
                           color, obj.exam.get_exam_type_display())

    exam_type.short_description = 'Type'

    def mc_display(self, obj):
        return self._score_badge(obj.student_mc_score)

    mc_display.short_description = 'MC'

    def reading_display(self, obj):
        return self._score_badge(obj.student_reading_score)

    reading_display.short_description = 'Reading'

    def listening_display(self, obj):
        return self._score_badge(obj.student_listening_score)

    listening_display.short_description = 'Listening'

    def writing_display(self, obj):
        return self._score_badge(obj.student_writing_score)

    writing_display.short_description = 'Writing'

    def total_display(self, obj):
        if obj.total_score is None:
            return format_html('<span style="color: gray;">N/A</span>')
        return format_html('<strong style="color: {}; font-size: 14px;">{:.1f}%</strong>',
                           self._get_score_color(obj.total_score), obj.total_score)

    total_display.short_description = 'Total'

    def graded_status(self, obj):
        if obj.is_graded:
            return format_html('<span style="color: green;">✓ Graded</span>')
        return format_html('<span style="color: orange;">⏳ Pending</span>')

    graded_status.short_description = 'Status'

    def _score_badge(self, score):
        if score == 0:
            return format_html('<span style="color: gray;">-</span>')
        return format_html('<span style="color: {};">{:.0f}</span>',
                           self._get_score_color(score), score)

    def _get_score_color(self, score):
        if score >= 90:
            return 'green'
        elif score >= 80:
            return 'blue'
        elif score >= 70:
            return 'orange'
        elif score >= 60:
            return 'darkorange'
        else:
            return 'red'


# ==========================================
# MC PROBLEM & ANSWER ADMIN
# ==========================================

class ExamMCAnswerInline(admin.TabularInline):
    model = ExamMCAnswer
    extra = 4
    fields = ['order', 'answer', 'is_correct']
    ordering = ['order']


@admin.register(ExamMCProblem)
class ExamMCProblemAdmin(admin.ModelAdmin):
    list_display = ['problem_preview', 'exam', 'order', 'answer_count']
    list_filter = ['exam__exam_type', 'exam__classroom__level']
    search_fields = ['problem', 'exam__name']
    ordering = ['exam', 'order']

    inlines = [ExamMCAnswerInline]

    def problem_preview(self, obj):
        return obj.problem[:80] + '...' if len(obj.problem) > 80 else obj.problem

    problem_preview.short_description = 'Problem'

    def answer_count(self, obj):
        return obj.answers.count()

    answer_count.short_description = 'Answers'


@admin.register(ExamMCAnswer)
class ExamMCAnswerAdmin(admin.ModelAdmin):
    list_display = ['answer_preview', 'problem_preview', 'is_correct_display', 'order']
    list_filter = ['is_correct', 'problem__exam__exam_type']
    search_fields = ['answer', 'problem__problem']

    def answer_preview(self, obj):
        return obj.answer[:60] + '...' if len(obj.answer) > 60 else obj.answer

    answer_preview.short_description = 'Answer'

    def problem_preview(self, obj):
        return obj.problem.problem[:50] + '...'

    problem_preview.short_description = 'Problem'

    def is_correct_display(self, obj):
        if obj.is_correct:
            return format_html('<span style="color: green; font-weight: bold;">✓ Correct</span>')
        return format_html('<span style="color: gray;">✗</span>')

    is_correct_display.short_description = 'Correct?'


@admin.register(ExamMCStudentAnswer)
class ExamMCStudentAnswerAdmin(admin.ModelAdmin):
    list_display = ['student_name', 'problem_preview', 'selected_answer_preview', 'correct_status', 'exam_date']
    list_filter = ['is_correct', 'exam_result__exam__exam_type']
    search_fields = ['exam_result__enrollment__student__user__username', 'problem__problem']
    date_hierarchy = 'exam_result__exam_date'

    def student_name(self, obj):
        return obj.exam_result.enrollment.student.user.username

    student_name.short_description = 'Student'

    def problem_preview(self, obj):
        return obj.problem.problem[:50] + '...'

    problem_preview.short_description = 'Problem'

    def selected_answer_preview(self, obj):
        return obj.selected_answer.answer[:50] + '...'

    selected_answer_preview.short_description = 'Selected Answer'

    def correct_status(self, obj):
        if obj.is_correct:
            return format_html('<span style="color: green; font-weight: bold;">✓</span>')
        return format_html('<span style="color: red; font-weight: bold;">✗</span>')

    correct_status.short_description = 'Result'

    def exam_date(self, obj):
        return obj.exam_result.exam_date

    exam_date.short_description = 'Date'


# ==========================================
# READING ADMIN
# ==========================================

class ExamReadingAnswerInline(admin.TabularInline):
    model = ExamReadingAnswer
    extra = 4
    fields = ['order', 'answer', 'is_correct']
    ordering = ['order']


@admin.register(ExamReadingPassage)
class ExamReadingPassageAdmin(admin.ModelAdmin):
    list_display = ['exam', 'passage_preview', 'problem_count']
    search_fields = ['passage', 'exam__name']

    def passage_preview(self, obj):
        return obj.passage[:100] + '...' if len(obj.passage) > 100 else obj.passage

    passage_preview.short_description = 'Passage'

    def problem_count(self, obj):
        return obj.reading_problems.count()

    problem_count.short_description = 'Problems'


@admin.register(ExamReadingProblem)
class ExamReadingProblemAdmin(admin.ModelAdmin):
    list_display = ['problem_preview', 'exam_name', 'order', 'answer_count']
    list_filter = ['passage__exam__exam_type', 'passage__exam__classroom__level']
    search_fields = ['problem', 'passage__exam__name']
    ordering = ['passage__exam', 'order']

    inlines = [ExamReadingAnswerInline]

    def problem_preview(self, obj):
        return obj.problem[:80] + '...' if len(obj.problem) > 80 else obj.problem

    problem_preview.short_description = 'Problem'

    def exam_name(self, obj):
        return obj.passage.exam.name

    exam_name.short_description = 'Exam'

    def answer_count(self, obj):
        return obj.answers.count()

    answer_count.short_description = 'Answers'


@admin.register(ExamReadingAnswer)
class ExamReadingAnswerAdmin(admin.ModelAdmin):
    list_display = ['answer_preview', 'problem_preview', 'is_correct_display', 'order']
    list_filter = ['is_correct', 'reading_problem__passage__exam__exam_type']
    search_fields = ['answer', 'reading_problem__problem']

    def answer_preview(self, obj):
        return obj.answer[:60] + '...' if len(obj.answer) > 60 else obj.answer

    answer_preview.short_description = 'Answer'

    def problem_preview(self, obj):
        return obj.reading_problem.problem[:50] + '...'

    problem_preview.short_description = 'Problem'

    def is_correct_display(self, obj):
        if obj.is_correct:
            return format_html('<span style="color: green; font-weight: bold;">✓ Correct</span>')
        return format_html('<span style="color: gray;">✗</span>')

    is_correct_display.short_description = 'Correct?'


@admin.register(ExamReadingStudentAnswer)
class ExamReadingStudentAnswerAdmin(admin.ModelAdmin):
    list_display = ['student_name', 'problem_preview', 'selected_answer_preview', 'correct_status', 'exam_date']
    list_filter = ['is_correct', 'exam_result__exam__exam_type']
    search_fields = ['exam_result__enrollment__student__user__username', 'reading_problem__problem']
    date_hierarchy = 'exam_result__exam_date'

    def student_name(self, obj):
        return obj.exam_result.enrollment.student.user.username

    student_name.short_description = 'Student'

    def problem_preview(self, obj):
        return obj.reading_problem.problem[:50] + '...'

    problem_preview.short_description = 'Problem'

    def selected_answer_preview(self, obj):
        return obj.selected_answer.answer[:50] + '...'

    selected_answer_preview.short_description = 'Selected Answer'

    def correct_status(self, obj):
        if obj.is_correct:
            return format_html('<span style="color: green; font-weight: bold;">✓</span>')
        return format_html('<span style="color: red; font-weight: bold;">✗</span>')

    correct_status.short_description = 'Result'

    def exam_date(self, obj):
        return obj.exam_result.exam_date

    exam_date.short_description = 'Date'


# ==========================================
# WRITING ADMIN
# ==========================================

@admin.register(ExamWritingProblem)
class ExamWritingProblemAdmin(admin.ModelAdmin):
    list_display = ['problem_preview', 'exam']
    search_fields = ['problem', 'exam__name']

    def problem_preview(self, obj):
        return obj.problem[:100] + '...' if len(obj.problem) > 100 else obj.problem

    problem_preview.short_description = 'Writing Prompt'


@admin.register(ExamWritingStudentAnswer)
class ExamWritingStudentAnswerAdmin(admin.ModelAdmin):
    list_display = ['student_name', 'exam_name', 'ai_score_display', 'word_count', 'exam_date']
    list_filter = ['exam_result__exam__exam_type', 'exam_result__exam__classroom__level']
    search_fields = ['exam_result__enrollment__student__user__username', 'writing_answer']
    readonly_fields = ['word_count', 'exam_date']
    date_hierarchy = 'exam_result__exam_date'

    fieldsets = (
        ('Student Info', {
            'fields': ('exam_result', 'writing_problem', 'exam_date')
        }),
        ('Answer', {
            'fields': ('writing_answer', 'word_count')
        }),
        ('AI Grading', {
            'fields': ('ai_score', 'ai_feedback')
        }),
    )

    def student_name(self, obj):
        return obj.exam_result.enrollment.student.user.username

    student_name.short_description = 'Student'

    def exam_name(self, obj):
        return obj.exam_result.exam.name

    exam_name.short_description = 'Exam'

    def ai_score_display(self, obj):
        if obj.ai_score is None:
            return format_html('<span style="color: gray;">Not graded</span>')
        color = 'green' if obj.ai_score >= 80 else 'orange' if obj.ai_score >= 60 else 'red'
        return format_html('<strong style="color: {}; font-size: 14px;">{}/100</strong>',
                           color, obj.ai_score)

    ai_score_display.short_description = 'AI Score'

    def word_count(self, obj):
        return len(obj.writing_answer.split())

    word_count.short_description = 'Words'

    def exam_date(self, obj):
        return obj.exam_result.exam_date

    exam_date.short_description = 'Date'


# ==========================================
# LISTENING ADMIN
# ==========================================

class ExamListeningAnswerInline(admin.TabularInline):
    model = ExamListeningAnswer
    extra = 4
    fields = ['order', 'answer', 'is_correct']
    ordering = ['order']


@admin.register(ExamListeningPassage)
class ExamListeningPassageAdmin(admin.ModelAdmin):
    list_display = ['exam', 'title', 'audio_file', 'problem_count']
    search_fields = ['title', 'exam__name']

    def problem_count(self, obj):
        return obj.listening_problems.count()

    problem_count.short_description = 'Problems'


@admin.register(ExamListeningProblem)
class ExamListeningProblemAdmin(admin.ModelAdmin):
    list_display = ['problem_preview', 'exam_name', 'order', 'answer_count']
    list_filter = ['listening_passage__exam__exam_type', 'listening_passage__exam__classroom__level']
    search_fields = ['problem', 'listening_passage__exam__name']
    ordering = ['listening_passage__exam', 'order']

    inlines = [ExamListeningAnswerInline]

    def problem_preview(self, obj):
        return obj.problem[:80] + '...' if len(obj.problem) > 80 else obj.problem

    problem_preview.short_description = 'Problem'

    def exam_name(self, obj):
        return obj.listening_passage.exam.name

    exam_name.short_description = 'Exam'

    def answer_count(self, obj):
        return obj.answers.count()

    answer_count.short_description = 'Answers'


@admin.register(ExamListeningAnswer)
class ExamListeningAnswerAdmin(admin.ModelAdmin):
    list_display = ['answer_preview', 'problem_preview', 'is_correct_display', 'order']
    list_filter = ['is_correct', 'listening_problem__listening_passage__exam__exam_type']
    search_fields = ['answer', 'listening_problem__problem']

    def answer_preview(self, obj):
        return obj.answer[:60] + '...' if len(obj.answer) > 60 else obj.answer

    answer_preview.short_description = 'Answer'

    def problem_preview(self, obj):
        return obj.listening_problem.problem[:50] + '...'

    problem_preview.short_description = 'Problem'

    def is_correct_display(self, obj):
        if obj.is_correct:
            return format_html('<span style="color: green; font-weight: bold;">✓ Correct</span>')
        return format_html('<span style="color: gray;">✗</span>')

    is_correct_display.short_description = 'Correct?'


@admin.register(ExamListeningStudentAnswer)
class ExamListeningStudentAnswerAdmin(admin.ModelAdmin):
    list_display = ['student_name', 'problem_preview', 'selected_answer_preview', 'correct_status', 'exam_date']
    list_filter = ['is_correct', 'exam_result__exam__exam_type']
    search_fields = ['exam_result__enrollment__student__user__username', 'listening_problem__problem']
    date_hierarchy = 'exam_result__exam_date'

    def student_name(self, obj):
        return obj.exam_result.enrollment.student.user.username

    student_name.short_description = 'Student'

    def problem_preview(self, obj):
        return obj.listening_problem.problem[:50] + '...'

    problem_preview.short_description = 'Problem'

    def selected_answer_preview(self, obj):
        return obj.selected_answer.answer[:50] + '...'

    selected_answer_preview.short_description = 'Selected Answer'

    def correct_status(self, obj):
        if obj.is_correct:
            return format_html('<span style="color: green; font-weight: bold;">✓</span>')
        return format_html('<span style="color: red; font-weight: bold;">✗</span>')

    correct_status.short_description = 'Result'

    def exam_date(self, obj):
        return obj.exam_result.exam_date

    exam_date.short_description = 'Date'


class EnrollmentInline(admin.TabularInline):
    model = Enrollment
    extra = 0
    fields = ['student', 'enrolled_at']
    readonly_fields = ['enrolled_at']
    show_change_link = True


@admin.register(Class)
class ClassAdmin(admin.ModelAdmin):
    list_display = ['level_badge', 'teacher_name', 'room', 'schedule', 'date_range',
                    'enrollment_status', 'is_active_badge', 'meeting_link_status']
    list_filter = ['level', 'is_active', 'teacher', 'start_date']
    search_fields = ['teacher__user__username', 'level', 'room']
    readonly_fields = ['class_statistics']
    date_hierarchy = 'start_date'

    fieldsets = (
        ('Class Information', {
            'fields': ('level', 'teacher', 'room', 'capacity', 'is_active')
        }),
        ('Schedule', {
            'fields': ('start_date', 'end_date', 'exam_date', 'schedule', 'meeting_link')
        }),
        ('Additional', {
            'fields': ('syllabus', 'class_statistics'),
            'classes': ('collapse',)
        }),
    )

    inlines = [EnrollmentInline]

    def level_badge(self, obj):
        colors = {
            'A1': '#ff6b6b', 'A2': '#ffa06b', 'B1': '#4dabf7',
            'B2': '#51cf66', 'C1': '#339af0', 'C2': '#845ef7'
        }
        color = colors.get(obj.level, '#868e96')
        return format_html(
            '<span style="background: {}; color: white; padding: 4px 10px; border-radius: 3px; font-weight: bold;">{}</span>',
            color, obj.level
        )

    level_badge.short_description = 'Level'
    level_badge.admin_order_field = 'level'

    def teacher_name(self, obj):
        name = obj.teacher.user.get_full_name() or obj.teacher.user.username
        url = reverse('admin:accounts_teacher_change', args=[obj.teacher.id])
        return format_html('<a href="{}">{}</a>', url, name)

    teacher_name.short_description = 'Teacher'
    teacher_name.admin_order_field = 'teacher__user__username'

    def date_range(self, obj):
        return format_html('{}<br><small>to {}</small>',
                           obj.start_date.strftime('%b %d, %Y'),
                           obj.end_date.strftime('%b %d, %Y'))

    date_range.short_description = 'Duration'

    def enrollment_status(self, obj):
        enrolled = obj.enrollments.count()
        capacity = obj.capacity
        percentage = (enrolled / capacity * 100) if capacity > 0 else 0

        if percentage >= 90:
            color = 'red'
            status = 'Full'
        elif percentage >= 70:
            color = 'orange'
            status = 'Almost Full'
        else:
            color = 'green'
            status = 'Available'

        return format_html(
            '<span style="color: {}; font-weight: bold;">{}/{}</span><br><small>{}</small>',
            color, enrolled, capacity, status
        )

    enrollment_status.short_description = 'Enrollment'

    def is_active_badge(self, obj):
        if obj.is_active:
            return format_html('<span style="color: green; font-weight: bold;">✓ Active</span>')
        return format_html('<span style="color: gray;">✗ Inactive</span>')

    is_active_badge.short_description = 'Status'

    def meeting_link_status(self, obj):
        if obj.meeting_link:
            return format_html('<a href="{}" target="_blank" style="color: blue;">🔗 Link</a>', obj.meeting_link)
        return format_html('<span style="color: gray;">No link</span>')

    meeting_link_status.short_description = 'Meeting'

    def class_statistics(self, obj):
        enrollments = obj.enrollments.all()
        if not enrollments:
            return format_html('<p style="color: gray;">No students enrolled yet.</p>')

        # Calculate attendance rate
        total_attendance = obj.enrollments.aggregate(
            total=Count('attendance_records'),
            present=Count('attendance_records', filter=Q(attendance_records__status='P'))
        )

        attendance_rate = 0
        if total_attendance['total'] > 0:
            attendance_rate = (total_attendance['present'] / total_attendance['total']) * 100

        html = '<div style="background: #f5f5f5; padding: 15px; border-radius: 5px;">'
        html += '<h3 style="margin-top: 0;">Class Statistics</h3>'
        html += f'<p><strong>Total Students:</strong> {enrollments.count()}</p>'
        html += f'<p><strong>Capacity Usage:</strong> {enrollments.count()}/{obj.capacity} ({enrollments.count() / obj.capacity * 100:.0f}%)</p>'
        html += f'<p><strong>Overall Attendance:</strong> {attendance_rate:.1f}%</p>'
        html += '</div>'

        return mark_safe(html)

    class_statistics.short_description = 'Statistics'

@admin.register(Enrollment)
class EnrollmentAdmin(admin.ModelAdmin):
    list_display = ['student_name', 'classroom_display', 'enrolled_at', 'attendance_rate',
                    'midterm_display', 'final_display', 'final_grade_display', 'letter_grade_badge']
    list_filter = ['classroom__level', 'enrolled_at', 'classroom__teacher']
    search_fields = ['student__user__username', 'student__user__first_name', 'student__user__last_name',
                     'classroom__level']
    readonly_fields = ['enrolled_at', 'grade_details']
    date_hierarchy = 'enrolled_at'

    fieldsets = (
        ('Enrollment Info', {
            'fields': ('student', 'classroom', 'enrolled_at')
        }),
        ('Performance', {
            'fields': ('grade_details',),
            'classes': ('collapse',)
        }),
    )

    def student_name(self, obj):
        name = obj.student.user.get_full_name() or obj.student.user.username
        url = reverse('admin:accounts_student_change', args=[obj.student.id])
        return format_html('<a href="{}">{}</a>', url, name)

    student_name.short_description = 'Student'
    student_name.admin_order_field = 'student__user__username'

    def classroom_display(self, obj):
        return f"{obj.classroom.level} - {obj.classroom.teacher.user.username}"

    classroom_display.short_description = 'Class'
    classroom_display.admin_order_field = 'classroom__level'

    def attendance_rate(self, obj):
        total = obj.attendance_records.count()
        if total == 0:
            return format_html('<span style="color: gray;">No data</span>')

        present = obj.attendance_records.filter(status='P').count()
        rate = (present / total) * 100

        color = 'green' if rate >= 90 else 'orange' if rate >= 75 else 'red'
        return format_html('<span style="color: {}; font-weight: bold;">{:.0f}%</span> ({}/{})',
                           color, rate, present, total)

    attendance_rate.short_description = 'Attendance'


    def midterm_display(self, obj):
        midterm_result = obj.exam_results.filter(exam__exam_type='M').first()
        if not midterm_result or midterm_result.total_score is None:
            return format_html('<span style="color: gray;">-</span>')
        score = midterm_result.total_score
        color = 'green' if score >= 90 else 'blue' if score >= 80 else 'orange' if score >= 70 else 'red'
        return format_html('<span style="color: {};">{:.1f}%</span>', color, score)

    midterm_display.short_description = 'Midterm'

    def final_display(self, obj):
        final_result = obj.exam_results.filter(exam__exam_type='F').first()
        if not final_result or final_result.total_score is None:
            return format_html('<span style="color: gray;">-</span>')
        score = final_result.total_score
        color = 'green' if score >= 90 else 'blue' if score >= 80 else 'orange' if score >= 70 else 'red'
        return format_html('<span style="color: {};">{:.1f}%</span>', color, score)

    final_display.short_description = 'Final'

    def final_grade_display(self, obj):
        grade = obj.final_grade
        if grade is None:
            return format_html('<span style="color: gray;">N/A</span>')
        color = 'green' if grade >= 90 else 'blue' if grade >= 80 else 'orange' if grade >= 70 else 'red'
        return format_html('<strong style="color: {}; font-size: 14px;">{:.1f}%</strong>', color, grade)

    final_grade_display.short_description = 'Final Grade'

    def letter_grade_badge(self, obj):
        grade = obj.final_grade
        if grade is None:
            letter = 'N/A'
        elif grade >= 90:
            letter = 'A'
        elif grade >= 80:
            letter = 'B'
        elif grade >= 70:
            letter = 'C'
        elif grade >= 60:
            letter = 'D'
        else:
            letter = 'F'
        colors = {'A': 'green', 'B': 'blue', 'C': 'orange', 'D': 'red', 'F': 'darkred', 'N/A': 'gray'}
        color = colors.get(letter, 'gray')
        return format_html(
            '<span style="background: {}; color: white; padding: 4px 10px; border-radius: 3px; font-weight: bold; font-size: 14px;">{}</span>',
            color, letter
        )

    letter_grade_badge.short_description = 'Letter'


    def grade_details(self, obj):
        html = '<div style="background: #f5f5f5; padding: 15px; border-radius: 5px;">'
        html += '<h3 style="margin-top: 0;">Grade Details</h3>'

        midterm_result = obj.exam_results.filter(exam__exam_type='M').first()
        final_result = obj.exam_results.filter(exam__exam_type='F').first()

        if midterm_result and midterm_result.total_score is not None:
            midterm = midterm_result.total_score
            html += f'<p><strong>Midterm:</strong> {midterm:.1f}% (40% weight = {midterm * 0.4:.1f} points)</p>'
        else:
            html += '<p><strong>Midterm:</strong> Not taken</p>'

        if final_result and final_result.total_score is not None:
            final = final_result.total_score
            html += f'<p><strong>Final:</strong> {final:.1f}% (60% weight = {final * 0.6:.1f} points)</p>'
        else:
            html += '<p><strong>Final:</strong> Not taken</p>'

        if obj.final_grade:
            grade = obj.final_grade
            if grade >= 90:
                letter = 'A'
            elif grade >= 80:
                letter = 'B'
            elif grade >= 70:
                letter = 'C'
            elif grade >= 60:
                letter = 'D'
            else:
                letter = 'F'
            status = 'Pass' if grade >= 60 else 'Fail'
            html += f'<hr><p><strong>Final Grade:</strong> {grade:.1f}% ({letter})</p>'
            html += f'<p><strong>Status:</strong> {status}</p>'
        else:
            html += '<hr><p style="color: gray;">Final grade will be calculated when exams are completed.</p>'

        html += '</div>'
        return mark_safe(html)


    grade_details.short_description = 'Grade Breakdown'


@admin.register(StudentAnswer)
class StudentAnswerAdmin(admin.ModelAdmin):
    list_display = ['student_name', 'problem_preview', 'selected_answer_preview', 'is_correct_badge', 'test_date']
    list_filter = ['is_correct', 'test_result__placement_test']
    search_fields = ['test_result__student__user__username', 'problem__problem']
    date_hierarchy = 'test_result__test_date'

    def student_name(self, obj):
        return obj.test_result.student.user.username

    student_name.short_description = 'Student'

    def problem_preview(self, obj):
        return obj.problem.problem[:50] + '...'

    problem_preview.short_description = 'Problem'

    def selected_answer_preview(self, obj):
        return obj.selected_answer.answer[:50] + '...'

    selected_answer_preview.short_description = 'Selected Answer'

    def is_correct_badge(self, obj):
        if obj.is_correct:
            return format_html('<span style="color: green; font-weight: bold;">✓</span>')
        return format_html('<span style="color: red; font-weight: bold;">✗</span>')

    is_correct_badge.short_description = 'Correct?'

    def test_date(self, obj):
        return obj.test_result.test_date

    test_date.short_description = 'Date'


@admin.register(Grade)
class GradeAdmin(admin.ModelAdmin):
    list_display = ['student_name', 'classroom_display', 'listening_grade', 'writing_grade', 'reading_grade', 'mc_grade']
    list_filter = ['enrollment__classroom__level', 'enrollment__classroom__teacher']
    search_fields = ['enrollment__student__user__username', 'enrollment__student__user__first_name', 'enrollment__student__user__last_name']

    def student_name(self, obj):
        name = obj.enrollment.student.user.get_full_name() or obj.enrollment.student.user.username
        url = reverse('admin:accounts_student_change', args=[obj.enrollment.student.id])
        return format_html('<a href="{}">{}</a>', url, name)

    student_name.short_description = 'Student'
    student_name.admin_order_field = 'enrollment__student__user__username'

    def classroom_display(self, obj):
        return f"{obj.enrollment.classroom.level} - {obj.enrollment.classroom.teacher.user.username}"

    classroom_display.short_description = 'Class'


@admin.register(RequestPartner)
class RequestPartnerAdmin(admin.ModelAdmin):
    list_display = ['student_name', 'status_badge', 'schedule_display', 'time_range']
    list_filter = ['status', 'monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday']
    search_fields = ['student__user__username', 'student__user__first_name', 'student__user__last_name']
    readonly_fields = ['schedule_summary']

    fieldsets = (
        ('Student Information', {
            'fields': ('student',)
        }),
        ('Schedule', {
            'fields': ('monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday', 'start_time', 'end_time')
        }),
        ('Status', {
            'fields': ('status',)
        }),
        ('Summary', {
            'fields': ('schedule_summary',),
            'classes': ('collapse',)
        }),
    )

    def student_name(self, obj):
        if obj.student:
            name = obj.student.user.get_full_name() or obj.student.user.username
            url = reverse('admin:accounts_student_change', args=[obj.student.id])
            return format_html('<a href="{}">{}</a>', url, name)
        return format_html('<span style="color: gray;">No student</span>')

    student_name.short_description = 'Student'

    def status_badge(self, obj):
        colors = {'P': 'orange', 'A': 'green', 'C': 'red'}
        color = colors.get(obj.status, 'gray')
        return format_html(
            '<span style="background: {}; color: white; padding: 4px 12px; border-radius: 3px; font-weight: bold;">{}</span>',
            color, obj.get_status_display()
        )

    status_badge.short_description = 'Status'
    status_badge.admin_order_field = 'status'

    def schedule_display(self, obj):
        days = []
        if obj.monday: days.append('Mon')
        if obj.tuesday: days.append('Tue')
        if obj.wednesday: days.append('Wed')
        if obj.thursday: days.append('Thu')
        if obj.friday: days.append('Fri')
        if obj.saturday: days.append('Sat')
        if obj.sunday: days.append('Sun')
        return ', '.join(days) if days else 'None'

    schedule_display.short_description = 'Days'

    def time_range(self, obj):
        return f"{obj.start_time} - {obj.end_time}"

    time_range.short_description = 'Time'

    def schedule_summary(self, obj):
        html = '<div style="background: #f5f5f5; padding: 15px; border-radius: 5px;">'
        html += '<h3 style="margin-top: 0;">Schedule Summary</h3>'
        html += f'<p><strong>Time:</strong> {obj.start_time} - {obj.end_time}</p>'
        html += '<p><strong>Available Days:</strong></p><ul>'
        days_map = {
            'monday': 'Monday', 'tuesday': 'Tuesday', 'wednesday': 'Wednesday',
            'thursday': 'Thursday', 'friday': 'Friday', 'saturday': 'Saturday', 'sunday': 'Sunday'
        }
        for day_key, day_name in days_map.items():
            if getattr(obj, day_key):
                html += f'<li>{day_name}</li>'
        html += '</ul>'
        html += f'<p><strong>Status:</strong> {obj.get_status_display()}</p>'
        html += '</div>'
        return mark_safe(html)

    schedule_summary.short_description = 'Schedule Details'


@admin.register(Attendance)
class AttendanceAdmin(admin.ModelAdmin):
    list_display = ['student_name', 'classroom', 'date', 'status_badge', 'marked_by_display', 'marked_at']
    list_filter = ['status', 'date', 'enrollment__classroom__level', 'enrollment__classroom__teacher']
    search_fields = ['enrollment__student__user__username', 'enrollment__student__user__first_name',
    'enrollment__student__user__last_name']
    readonly_fields = ['marked_at']
    date_hierarchy = 'date'
    fieldsets = (
        ('Attendance Info', {
            'fields': ('enrollment', 'date', 'status')
        }),
        ('Marking Info', {
            'fields': ('marked_by', 'marked_at')
        }),
    )

    def student_name(self, obj):
        name = obj.enrollment.student.user.get_full_name() or obj.enrollment.student.user.username
        url = reverse('admin:accounts_student_change', args=[obj.enrollment.student.id])
        return format_html('<a href="{}">{}</a>', url, name)
    student_name.short_description = 'Student'
    student_name.admin_order_field = 'enrollment__student__user__username'

    def classroom(self, obj):
        return f"{obj.enrollment.classroom.level} - {obj.enrollment.classroom.teacher.user.username}"
    classroom.short_description = 'Class'
    classroom.admin_order_field = 'enrollment__classroom__level'

    def status_badge(self, obj):
        if obj.status == 'P':
            return format_html('<span style="background: green; color: white; padding: 4px 12px; border-radius: 3px; font-weight: bold;">Present</span>')
        return format_html('<span style="background: red; color: white; padding: 4px 12px; border-radius: 3px; font-weight: bold;">Absent</span>')
    status_badge.short_description = 'Status'
    status_badge.admin_order_field = 'status'

    def marked_by_display(self, obj):
        if obj.marked_by:
            return obj.marked_by.user.username
        return format_html('<span style="color: gray;">System</span>')
    marked_by_display.short_description = 'Marked By'

    def get_search_results(self, request, queryset, search_term):
        """Enhanced search to handle deep lookups"""
        queryset, use_distinct = super().get_search_results(request, queryset, search_term)
        if search_term:
            queryset = queryset.filter(
                Q(enrollment__student__user__username__icontains=search_term) |
                Q(enrollment__student__user__email__icontains=search_term) |
                Q(enrollment__student__user__first_name__icontains=search_term) |
                Q(enrollment__student__user__last_name__icontains=search_term)
            )
            use_distinct = True
        return queryset, use_distinct


@admin.register(PartnerGroup)
class PartnerGroupAdmin(admin.ModelAdmin):
    list_display = ['partner_display', 'level_badge', 'meeting_link_status',
                    'created_at', 'is_active_badge', 'session_count']
    list_filter = ['level', 'created_at', 'meeting_link']
    search_fields = ['student1__user__username', 'student2__user__username',
                     'student1__user__first_name', 'student2__user__first_name']
    readonly_fields = ['created_at', 'partner_summary']
    date_hierarchy = 'created_at'

    fieldsets = (
        ('Partner Information', {
            'fields': ('student1', 'student2', 'level')
        }),
        ('Settings', {
            'fields': ('meeting_link', 'created_at')
        }),
        ('Summary', {
            'fields': ('partner_summary',),
            'classes': ('collapse',)
        }),
    )

    def partner_display(self, obj):
        return format_html(
            '<strong>{}</strong> ↔ <strong>{}</strong>',
            obj.student1.user.username,
            obj.student2.user.username
        )

    partner_display.short_description = 'Partners'

    def level_badge(self, obj):
        colors = {
            'A1': '#ff6b6b', 'A2': '#ffa06b', 'B1': '#4dabf7',
            'B2': '#51cf66', 'C1': '#339af0', 'C2': '#845ef7'
        }
        color = colors.get(obj.level, '#868e96')
        return format_html(
            '<span style="background: {}; color: white; padding: 4px 10px; border-radius: 3px; font-weight: bold;">{}</span>',
            color, obj.level
        )

    level_badge.short_description = 'Level'
    level_badge.admin_order_field = 'level'

    def is_active_badge(self, obj):
        # PartnerGroup doesn't have is_active field, so we'll show based on existence
        return format_html('<span style="color: green; font-weight: bold;">✓ Active</span>')

    is_active_badge.short_description = 'Status'

    def meeting_link_status(self, obj):
        if obj.meeting_link:
            return format_html(
                '<a href="{}" target="_blank" style="color: blue;">🔗 Link</a>',
                obj.meeting_link
            )
        return format_html('<span style="color: gray;">No link</span>')

    meeting_link_status.short_description = 'Meeting'

    def session_count(self, obj):
        # If you add a PartnerSession model later
        # count = obj.sessions.count()
        # return format_html('<strong>{}</strong> sessions', count)
        return format_html('<span style="color: gray;">-</span>')

    session_count.short_description = 'Sessions'

    def partner_summary(self, obj):
        html = '<div style="background: #f5f5f5; padding: 15px; border-radius: 5px;">'
        html += '<h3 style="margin-top: 0;">Partnership Details</h3>'

        # Student 1 info
        html += f'<p><strong>Student 1:</strong> {obj.student1.user.get_full_name() or obj.student1.user.username}</p>'
        html += f'<p style="margin-left: 20px;">Level: {obj.student1.test_result.calculated_level if hasattr(obj.student1, "test_result") else "N/A"}</p>'

        # Student 2 info
        html += f'<p><strong>Student 2:</strong> {obj.student2.user.get_full_name() or obj.student2.user.username}</p>'
        html += f'<p style="margin-left: 20px;">Level: {obj.student2.test_result.calculated_level if hasattr(obj.student2, "test_result") else "N/A"}</p>'

        html += f'<hr><p><strong>Partnership Level:</strong> {obj.level}</p>'
        html += f'<p><strong>Created:</strong> {obj.created_at.strftime("%B %d, %Y")}</p>'
        html += f'<p><strong>Status:</strong> Active ✓</p>'

        html += '</div>'
        return mark_safe(html)

    partner_summary.short_description = 'Summary'

    def get_search_results(self, request, queryset, search_term):
        """Enhanced search for both students"""
        queryset, use_distinct = super().get_search_results(request, queryset, search_term)
        if search_term:
            queryset = queryset.filter(
                Q(student1__user__username__icontains=search_term) |
                Q(student2__user__username__icontains=search_term) |
                Q(student1__user__first_name__icontains=search_term) |
                Q(student2__user__first_name__icontains=search_term) |
                Q(student1__user__last_name__icontains=search_term) |
                Q(student2__user__last_name__icontains=search_term)
            )
            use_distinct = True
        return queryset, use_distinct