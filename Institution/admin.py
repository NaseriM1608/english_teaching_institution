from django.contrib import admin
from .models import (
    PlacementTest, MultipleChoiceProblem, Answer,
    StudentAnswer, Class, Enrollment, Attendance,
    ReadingAnswer, ReadingProblem,WritingProblem,
    WritingStudentAnswer
)

class AnswerInline(admin.TabularInline):
    model = Answer
    extra = 4

class ReadingAnswerInline(admin.TabularInline):
    model = ReadingAnswer
    extra = 4

@admin.register(PlacementTest)
class PlacementTestAdmin(admin.ModelAdmin):
    list_display = ['student', 'test_date', 'mc_score', 'reading_score', 'writing_score']
    list_filter = ['test_date']
    search_fields = ['student__user__username', 'student__user__email']

@admin.register(MultipleChoiceProblem)
class MultipleChoiceProblemsAdmin(admin.ModelAdmin):
    list_display = ['id', 'problem']
    search_fields = ['problem']
    inlines = [AnswerInline]

@admin.register(Answer)
class AnswersAdmin(admin.ModelAdmin):
    list_display = ['answer', 'problem', 'is_correct']
    list_filter = ['is_correct', 'problem']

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
    list_display = ['placement_test', 'writing_problem', 'ai_score']
    readonly_fields = ['ai_score', 'ai_feedback']
    search_fields = ['placement_test__student__user__username']

@admin.register(Class)
class ClassAdmin(admin.ModelAdmin):
    list_display = ['level', 'teacher', 'room', 'start_date', 'end_date', 'is_active', 'capacity']
    list_filter = ['level', 'is_active', 'teacher']
    search_fields = ['teacher__user__username']

@admin.register(Enrollment)
class EnrollmentAdmin(admin.ModelAdmin):
    list_display = ['student', 'classroom', 'score']
    list_filter = ['classroom']
    search_fields = ['student__user__username', 'classroom__level']

@admin.register(StudentAnswer)
class StudentAnswerAdmin(admin.ModelAdmin):
    list_display = ['placement_test', 'problem', 'selected_answer', 'is_correct']
    list_filter = ['is_correct', 'placement_test']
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