from django.contrib import admin
from .models import *

class AnswerInline(admin.TabularInline):
    model = Answer
    extra = 4


class ReadingProblemInline(admin.TabularInline):
    model = ReadingProblem
    extra = 4


class ReadingAnswerInline(admin.TabularInline):
    model = ReadingAnswer
    extra = 4


class McProblemInline(admin.TabularInline):
    model = MultipleChoiceProblem
    extra = 4


@admin.register(PlacementTest)
class PlacementTestAdmin(admin.ModelAdmin):
    list_display = ['name', 'is_active']
    list_filter = ['created_at', 'is_active']
    list_editable = ['is_active']
    inlines = [McProblemInline]


@admin.register(TestResult)
class TestResultAdmin(admin.ModelAdmin):
    list_display = ['student', 'test_date', 'mc_score', 'reading_score', 'writing_score']
    list_filter = ['test_date']


@admin.register(MultipleChoiceProblem)
class MultipleChoiceProblemsAdmin(admin.ModelAdmin):
    list_display = ['id', 'problem']
    search_fields = ['problem']
    inlines = [AnswerInline]


@admin.register(Answer)
class AnswersAdmin(admin.ModelAdmin):
    list_display = ['answer', 'problem', 'is_correct']
    list_filter = ['is_correct', 'problem']


@admin.register(ReadingPassage)
class ReadingPassageAdmin(admin.ModelAdmin):
    list_display = ['passage']
    inlines = [ReadingProblemInline]


@admin.register(ReadingProblem)
class ReadingProblemAdmin(admin.ModelAdmin):
    list_display = ['id', 'problem']
    search_fields = ['problem']
    inlines = [ReadingAnswerInline]


@admin.register(WritingProblem)
class WritingProblemAdmin(admin.ModelAdmin):
    list_display = ['id', 'problem']
    search_fields = ['problem']


@admin.register(WritingStudentAnswer)
class WritingStudentAnswerAdmin(admin.ModelAdmin):
    list_display = ['writing_problem', 'ai_score']
    readonly_fields = ['ai_score', 'ai_feedback']
    search_fields = ['problem__placement_test__student__user__username']


@admin.register(ListeningPassage)
class ListeningPassageAdmin(admin.ModelAdmin):
    list_display = ['id', 'title']
    search_fields = ['title']


@admin.register(ListeningProblem)
class ListeningProblemAdmin(admin.ModelAdmin):
    list_display = ['id', 'problem']
    list_filter = ['problem']
    search_fields = ['problem']


@admin.register(ListeningAnswer)
class ListeningAnswerAdmin(admin.ModelAdmin):
    list_display = ['id', 'answer', 'is_correct']
    search_fields = ['answer']


@admin.register(ListeningStudentAnswer)
class ListeningStudentAnswerAdmin(admin.ModelAdmin):
    list_display = ['selected_answer', 'is_correct']
    list_filter = ['is_correct']

@admin.register(Class)
class ClassAdmin(admin.ModelAdmin):
    list_display = ['level', 'teacher', 'room', 'start_date', 'end_date', 'is_active', 'capacity']
    list_filter = ['level', 'is_active', 'teacher']
    list_editable = ['is_active']
    search_fields = ['teacher__user__username']


@admin.register(Enrollment)
class EnrollmentAdmin(admin.ModelAdmin):
    list_display = ['student', 'classroom', 'score']
    list_filter = ['classroom']
    search_fields = ['student__user__username', 'classroom__level']


@admin.register(StudentAnswer)
class StudentAnswerAdmin(admin.ModelAdmin):
    list_display = ['problem', 'selected_answer', 'is_correct']
    list_filter = ['is_correct']
    search_fields = ['problem__problem']


@admin.register(Attendance)
class AttendanceAdmin(admin.ModelAdmin):
    list_display = ['enrollment', 'date', 'status', 'marked_by']
    list_filter = ['status', 'date', 'enrollment__classroom']
    search_fields = ['date']
    
    def get_search_results(self, request, queryset, search_term):
        """Custom search to handle deep lookups for student username"""
        queryset, use_distinct = super().get_search_results(request, queryset, search_term)
        if search_term:
            # Search by student username and email
            queryset = queryset.filter(
                enrollment__student__user__username__icontains=search_term
            ) | queryset.filter(
                enrollment__student__user__email__icontains=search_term
            )
            use_distinct = True
        return queryset, use_distinct