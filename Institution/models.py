from django.db import models
from Accounts.models import Teacher, Student
from django.core.validators import MaxValueValidator, MinValueValidator


class PlacementTest(models.Model):
    """Template for a placement test - reusable across all students"""
    name = models.CharField(max_length=200)
    created_at = models.DateTimeField(auto_now_add=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.name}"


class TestResult(models.Model):
    """Records when a student takes a placement test"""
    student = models.OneToOneField(Student, on_delete=models.CASCADE, related_name='test_result')
    placement_test = models.ForeignKey(PlacementTest, on_delete=models.CASCADE, related_name='results')
    test_date = models.DateTimeField(auto_now_add=True)
    calculated_level = models.CharField(max_length=5, blank=True)
    student_mc_score = models.FloatField(default=0)
    student_reading_score = models.FloatField(default=0)
    student_writing_score = models.FloatField(default=0)
    student_listening_score = models.FloatField(default=0)

    def __str__(self):
        return f"{self.student.user.username} - {self.placement_test.name} ({self.test_date.date()})"

    @property
    def mc_score(self):
        """Count of correct MC answers"""
        return self.mc_student_answers.filter(is_correct=True).count()

    @property
    def mc_count(self):
        """Number of MC problems in this test"""
        return self.placement_test.mc_problems.count()

    @property
    def reading_score(self):
        """Count of correct Reading answers"""
        return self.reading_student_answers.filter(is_correct=True).count()

    @property
    def reading_count(self):
        """Number of Reading problems in this test"""
        return self.placement_test.reading_passage.reading_problems.count()

    @property
    def writing_score(self):
        """Return AI score for the writing answer (expected 0..100)."""
        try:
            ws = self.writing_student_answer
            return ws.ai_score
        except WritingStudentAnswer.DoesNotExist:
            return 0

    @property
    def listening_score(self):
        return self.listening_student_answers.filter(is_correct=True).count()

    @property
    def listening_count(self):
        return self.placement_test.listening_passage.listening_problems.count()

    def calculate_weighted_score(self):
        """
        Normalize each component to 0..100, then apply weights:
          writing 40%, reading 35%, mc 25%
        Returns a number 0..100.
        """
        mc_pct = (self.mc_score / self.mc_count * 100) if self.mc_count > 0 else 0
        reading_pct = (self.reading_score / self.reading_count * 100) if self.reading_count > 0 else 0
        writing_pct = float(self.writing_score)

        weighted = (writing_pct * 0.40) + (reading_pct * 0.35) + (mc_pct * 0.25)
        return weighted


class MultipleChoiceProblem(models.Model):
    """MC problems belong to a test template"""
    problem = models.CharField(max_length=500)
    placement_test = models.ForeignKey(PlacementTest, on_delete=models.CASCADE, related_name='mc_problems')

    def __str__(self):
        return f"Problem {self.id}: {self.problem[:50]}..."


class Answer(models.Model):
    """Possible answers for MC problems"""
    answer = models.CharField(max_length=500)
    problem = models.ForeignKey(MultipleChoiceProblem, on_delete=models.CASCADE, related_name='answers')
    is_correct = models.BooleanField(default=False)

    def __str__(self):
        return f"Answer {self.id} ({'✓' if self.is_correct else '✗'})"


class ReadingPassage(models.Model):
    passage = models.TextField()
    placement_test = models.OneToOneField(PlacementTest, on_delete=models.CASCADE, related_name='reading_passage')

    def __str__(self):
        return self.passage

class ReadingProblem(models.Model):
    """Reading problems belong to a test template"""
    problem = models.CharField(max_length=200)
    passage = models.ForeignKey(ReadingPassage, on_delete=models.CASCADE, related_name="reading_problems")

    def __str__(self):
        return f"Reading Problem {self.id}: {self.problem[:50]}..."


class ReadingAnswer(models.Model):
    """Possible answers for reading problems"""
    answer = models.CharField(max_length=500)
    reading_problem = models.ForeignKey(ReadingProblem, on_delete=models.CASCADE, related_name='answers')
    is_correct = models.BooleanField(default=False)

    def __str__(self):
        return f"Answer {self.id} for Problem {self.reading_problem.id} ({'✓' if self.is_correct else '✗'})"


class WritingProblem(models.Model):
    """Writing prompt belongs to a test template"""
    problem = models.TextField()
    placement_test = models.OneToOneField(PlacementTest, on_delete=models.CASCADE, related_name='writing_problem')

    def __str__(self):
        return f"Writing Problem {self.id}: {self.problem[:50]}..."


class StudentAnswer(models.Model):
    """Student's selected answer for an MC problem"""
    test_result = models.ForeignKey(TestResult, on_delete=models.CASCADE, related_name='mc_student_answers')
    problem = models.ForeignKey(MultipleChoiceProblem, on_delete=models.CASCADE, related_name='student_answers')
    selected_answer = models.ForeignKey(Answer, on_delete=models.CASCADE)
    is_correct = models.BooleanField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['test_result', 'problem'], name='unique_student_answer_per_problem')
        ]

    def __str__(self):
        return f"{self.test_result.student.user.username} - Problem {self.problem.id} ({'✓' if self.is_correct else '✗'})"


class ReadingStudentAnswer(models.Model):
    """Student's selected answer for a reading problem"""
    test_result = models.ForeignKey(TestResult, on_delete=models.CASCADE, related_name='reading_student_answers')
    reading_problem = models.ForeignKey(ReadingProblem, on_delete=models.CASCADE, related_name='reading_student_answers')
    selected_answer = models.ForeignKey(ReadingAnswer, on_delete=models.CASCADE)
    is_correct = models.BooleanField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['test_result', 'reading_problem'],
                                    name='unique_reading_answer_per_problem')
        ]

    def __str__(self):
        return f"{self.test_result.student.user.username} - Reading Problem {self.reading_problem.id} ({'✓' if self.is_correct else '✗'})"


class WritingStudentAnswer(models.Model):
    """Student's writing answer"""
    test_result = models.OneToOneField(TestResult, on_delete=models.CASCADE, related_name='writing_student_answer')
    writing_problem = models.ForeignKey(WritingProblem, on_delete=models.CASCADE, related_name='student_answers')
    writing_answer = models.TextField()
    ai_score = models.PositiveIntegerField(
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        null=True,
        blank=True
    )
    ai_feedback = models.TextField(null=True, blank=True)

    def __str__(self):
        return f"Writing Answer for {self.test_result.student.user.username} - Score: {self.ai_score}"


class ListeningPassage(models.Model):
    """
    One audio file per PlacementTest.
    """
    placement_test = models.OneToOneField(
        PlacementTest,
        on_delete=models.CASCADE,
        related_name='listening_passage'
    )
    audio_file = models.FileField(upload_to='listening_audio/')
    title = models.CharField(max_length=200, blank=True, null=True)

    def __str__(self):
        return f"Listening for {self.placement_test.name}"


class ListeningProblem(models.Model):
    """
    Questions related to the audio.
    """
    listening_passage = models.ForeignKey(
        ListeningPassage,
        on_delete=models.CASCADE,
        related_name='listening_problems'
    )
    problem = models.CharField(max_length=100)

    def __str__(self):
        return f"Listening Question {self.id}"


class ListeningAnswer(models.Model):
    """
    Options for listening questions.
    """
    listening_problem = models.ForeignKey(
        ListeningProblem,
        on_delete=models.CASCADE,
        related_name='answers'
    )
    answer = models.CharField(max_length=500)
    is_correct = models.BooleanField(default=False)

    def __str__(self):
        return f"Answer {self.id} ({'✓' if self.is_correct else '✗'})"


class ListeningStudentAnswer(models.Model):
    """
    Student's selected answer.
    """
    test_result = models.ForeignKey(
        TestResult,
        on_delete=models.CASCADE,
        related_name='listening_student_answers'
    )
    listening_problem = models.ForeignKey(
        ListeningProblem,
        on_delete=models.CASCADE,
        related_name='student_answers'
    )
    selected_answer = models.ForeignKey(
        ListeningAnswer,
        on_delete=models.CASCADE
    )
    is_correct = models.BooleanField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['test_result', 'listening_problem'],
                name='unique_listening_answer_per_problem'
            )
        ]

    def __str__(self):
        return f"{self.test_result.student.user.username} - Listening Q{self.listening_problem.id}"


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
    score = models.PositiveIntegerField(default = 0, null=True, blank=True)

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
        ordering = ['-date']

    @property
    def student_username(self):
        return self.enrollment.student.user.username

    def __str__(self):
        return f"{self.enrollment.student} - {self.date} - {self.status}"