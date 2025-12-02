from django.db import models
from Accounts.models import Teacher, Student


class PlacementTest(models.Model):
    test_date = models.DateTimeField(auto_now_add=True)
    student = models.OneToOneField(Student, on_delete=models.CASCADE)
    calculated_level = models.CharField(max_length=5)

    @property
    def mc_score(self):
        """Calculate and save the score"""
        return self.mc_answers.filter(is_correct=True).count()

    @property
    def reading_score(self):
        return self.reading_answers.filter(is_correct=True).count()

    @property
    def mc_count(self):
        return self.mc_answers.count()

    @property
    def writing_score(self):
        try:
            return self.writing_answer.ai_score
        except WritingStudentAnswer.DoesNotExist:
            return 0

    @property
    def reading_count(self):
        return self.reading_answers.count()

    def calculate_weighted_score(self):
        """Calculate weighted score with safe division"""
        writing_component = self.writing_score * 0.4

        # Avoid division by zero
        reading_component = (self.reading_score / self.reading_count * 0.35) if self.reading_count > 0 else 0
        mc_component = (self.mc_score / self.mc_count * 0.25) if self.mc_count > 0 else 0

        return writing_component + reading_component + mc_component

    def __str__(self):
        return f"Placement Test - {self.student.user.username} ({self.test_date.date()})"


class WritingProblem(models.Model):
    problem = models.TextField(max_length=500)

    def __str__(self):
        return f"Writing Problem {self.id}: {self.problem[:50]}..."


class WritingStudentAnswer(models.Model):
    writing_problem = models.ForeignKey(WritingProblem, on_delete=models.CASCADE)
    placement_test = models.OneToOneField(PlacementTest, on_delete=models.CASCADE, related_name='writing_answer')
    writing_answer = models.TextField(max_length=500)
    ai_score = models.PositiveIntegerField()
    ai_feedback = models.TextField(null=True, blank=True)

    def __str__(self):
        return f"Writing Answer for {self.placement_test.student.user.username} - Score: {self.ai_score}"


class ReadingProblem(models.Model):
    problem = models.TextField(max_length=500)

    def __str__(self):
        return f"Reading Problem {self.id}: {self.problem[:50]}..."


class ReadingAnswer(models.Model):
    answer = models.CharField(max_length=500)
    reading_problem = models.ForeignKey(ReadingProblem, on_delete=models.CASCADE, related_name='answers')
    is_correct = models.BooleanField(default=False)

    def __str__(self):
        return f"Answer {self.id} for Problem {self.reading_problem.id} ({'✓' if self.is_correct else '✗'})"


class ReadingStudentAnswer(models.Model):
    placement_test = models.ForeignKey(PlacementTest, on_delete=models.CASCADE, related_name="reading_answers")
    reading_problem = models.ForeignKey(ReadingProblem, on_delete=models.CASCADE)
    selected_answer = models.ForeignKey(ReadingAnswer, on_delete=models.CASCADE)
    is_correct = models.BooleanField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['placement_test', 'reading_problem'],
                                    name='unique_reading_answer_per_problem')
        ]

    def __str__(self):
        return f"{self.placement_test.student.user.username} - Reading Problem {self.reading_problem.id} ({'✓' if self.is_correct else '✗'})"


class MultipleChoiceProblem(models.Model):
    problem = models.CharField(max_length=500)

    def __str__(self):
        return f"Problem {self.id}: {self.problem[:50]}..."


class Answer(models.Model):
    answer = models.CharField(max_length=500)
    problem = models.ForeignKey(MultipleChoiceProblem, on_delete=models.CASCADE, related_name='answers')
    is_correct = models.BooleanField(default=False)

    def __str__(self):
        return f"Answer {self.id} ({'✓' if self.is_correct else '✗'})"


class StudentAnswer(models.Model):
    placement_test = models.ForeignKey(PlacementTest, on_delete=models.CASCADE, related_name='mc_answers')
    problem = models.ForeignKey(MultipleChoiceProblem, on_delete=models.CASCADE)
    selected_answer = models.ForeignKey(Answer, on_delete=models.CASCADE)
    is_correct = models.BooleanField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['placement_test', 'problem'], name='unique_student_answer_per_problem')
        ]

    def __str__(self):
        return f"{self.placement_test.student} - Problem {self.problem.id} ({'✓' if self.is_correct else '✗'})"


class Class(models.Model):
    room = models.CharField(max_length=50, null=True, blank=True)
    teacher = models.ForeignKey(Teacher, on_delete=models.CASCADE, related_name='classes')
    start_date = models.DateTimeField()
    end_date = models.DateTimeField()
    exam_date = models.DateTimeField()
    schedule = models.CharField(null=True, blank=True, max_length=100)
    meeting_link = models.URLField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    capacity = models.PositiveIntegerField()
    level = models.CharField(max_length=10)
    syllabus = models.CharField(null=True, blank=True, max_length=100)

    class Meta:
        verbose_name_plural = 'Classes'

    def __str__(self):
        return f"{self.level} - {self.teacher.user.username} ({'Active' if self.is_active else 'Inactive'})"


class Enrollment(models.Model):
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name='enrollments')
    classroom = models.ForeignKey(Class, on_delete=models.CASCADE, related_name='enrollments')
    score = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['student', 'classroom'], name='unique_student_enrollment')
        ]

    def __str__(self):
        return f"{self.student.user.username} - {self.classroom.level}"


class Attendance(models.Model):
    ATTENDANCE_CHOICES = [
        ('P', 'Present'),
        ('A', 'Absent'),
    ]

    enrollment = models.ForeignKey(Enrollment, on_delete=models.CASCADE, related_name='attendance_records')
    date = models.DateField()
    status = models.CharField(max_length=10, choices=ATTENDANCE_CHOICES, default='P')
    marked_by = models.ForeignKey(Teacher, on_delete=models.SET_NULL, null=True, blank=True)
    marked_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['enrollment', 'date'], name='unique_attendance_per_day')
        ]
        ordering = ['-date']  # Most recent first

    @property
    def student_username(self):
        """Helper property for admin search"""
        return self.enrollment.student.user.username

    def __str__(self):
        return f"{self.enrollment.student} - {self.date} - {self.status}"