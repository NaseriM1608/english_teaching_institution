from django.core.exceptions import ValidationError
from django.db import models
from Accounts.models import Teacher, Student
from django.core.validators import MaxValueValidator, MinValueValidator


class PlacementTest(models.Model):
    """Template for a placement test - reusable across all students"""
    name = models.CharField(max_length=200)
    created_at = models.DateTimeField(auto_now_add=True)
    is_active = models.BooleanField(default=True)
    duration_minutes = models.PositiveIntegerField(default=70)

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
    placement_test = models.ForeignKey(PlacementTest, on_delete=models.CASCADE, related_name='writing_problems')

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
    test_result = models.ForeignKey(TestResult, on_delete=models.CASCADE, related_name='writing_student_answers')
    writing_problem = models.ForeignKey(WritingProblem, on_delete=models.CASCADE, related_name='student_answers')
    writing_answer = models.TextField(null=True, blank=True)
    ai_score = models.PositiveIntegerField(
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        default=0
    )
    ai_feedback = models.TextField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['test_result', 'writing_problem'], name='unique_writing_answer_per_problem')
        ]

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


class Exam(models.Model):
    EXAM_TYPE_CHOICES = [('M','Midterm Exam'), ('F','Final Exam')]
    classroom = models.ForeignKey(Class, on_delete=models.CASCADE, related_name='exams')
    name = models.CharField(max_length=200)
    exam_type = models.CharField(max_length=10, choices=EXAM_TYPE_CHOICES)
    scheduled_date = models.DateTimeField(null=True, blank=True)
    duration_minutes = models.PositiveIntegerField(default=90)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['classroom','exam_type'], name='unique_class_exam_type')
        ]

    def __str__(self):
        return f"{self.name} - {self.classroom.level} ({self.get_exam_type_display()})"


class Enrollment(models.Model):
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name='enrollments')
    classroom = models.ForeignKey(Class, on_delete=models.CASCADE, related_name='enrollments')
    enrolled_at = models.DateTimeField(auto_now_add=True)

    @property
    def final_grade(self):
        """Calculate final grade: 40% midterm + 60% final"""
        midterm = self.exam_results.filter(exam__exam_type='M').first()
        final = self.exam_results.filter(exam__exam_type='F').first()

        if midterm and final:
            return (midterm.total_score * 0.4) + (final.total_score * 0.6)
        elif final:
            return final.total_score
        elif midterm:
            return midterm.total_score
        return None

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['student', 'classroom'], name='unique_student_enrollment')
        ]

    def __str__(self):
        return f"{self.student.user.username} - {self.classroom.level}"




class ExamResult(models.Model):
    """Records when a student takes a midterm or final"""
    enrollment = models.ForeignKey(Enrollment, on_delete=models.CASCADE, related_name='exam_results')
    exam = models.ForeignKey(Exam, on_delete=models.CASCADE, related_name='results')
    exam_date = models.DateTimeField(auto_now_add=True)

    # Normalized scores (0-100)
    student_mc_score = models.FloatField(default=0)
    student_reading_score = models.FloatField(default=0)
    student_writing_score = models.FloatField(default=0)
    student_listening_score = models.FloatField(default=0)

    # Final grade (average of 4 skills)
    total_score = models.FloatField(null=True, blank=True)

    # Grading status
    is_graded = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['enrollment', 'exam'],
                name='unique_student_exam'
            )
        ]

    def __str__(self):
        return f"{self.enrollment.student.user.username} - {self.exam.name}"

    # Properties for counting correct answers (like your placement test)
    @property
    def mc_score(self):
        """Count of correct MC answers"""
        return self.mc_student_answers.filter(is_correct=True).count()

    @property
    def mc_count(self):
        """Number of MC problems in this exam"""
        return self.exam.mc_problems.count()

    @property
    def reading_score(self):
        """Count of correct Reading answers"""
        return self.reading_student_answers.filter(is_correct=True).count()

    @property
    def reading_count(self):
        """Number of Reading problems in this exam"""
        return self.exam.reading_passage.reading_problems.count()

    @property
    def writing_score(self):
        """Return AI score for the writing answer (0..100)"""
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
        return self.exam.listening_passage.listening_problems.count()

    def finalize_exam(self):
        """Calculate and store scores after exam submission"""
        # Calculate normalized percentages
        self.student_mc_score = (self.mc_score / self.mc_count * 100) if self.mc_count > 0 else 0
        self.student_reading_score = (self.reading_score / self.reading_count * 100) if self.reading_count > 0 else 0
        self.student_listening_score = (
                    self.listening_score / self.listening_count * 100) if self.listening_count > 0 else 0
        # student_writing_score is set by AI grading

        # Calculate total (average of 4 skills)
        scores = [
            self.student_mc_score,
            self.student_reading_score,
            self.student_writing_score,
            self.student_listening_score
        ]
        self.total_score = (self.student_mc_score * 0.1
                            + self.student_reading_score * 0.3
                            + self.student_listening_score * 0.3
                            + self.student_writing_score * 0.3)
        self.is_graded = True
        self.save()


# ==============================================
# MC PROBLEMS (Same structure as placement test)
# ==============================================

class ExamMCProblem(models.Model):
    """MC problems for exams"""
    problem = models.CharField(max_length=500)
    exam = models.ForeignKey(Exam, on_delete=models.CASCADE, related_name='mc_problems')
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['order']

    def __str__(self):
        return f"MC Problem {self.id}: {self.problem[:50]}..."


class ExamMCAnswer(models.Model):
    """Possible answers for MC problems"""
    answer = models.CharField(max_length=500)
    problem = models.ForeignKey(ExamMCProblem, on_delete=models.CASCADE, related_name='answers')
    is_correct = models.BooleanField(default=False)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['order']

    def __str__(self):
        return f"Answer {self.id} ({'✓' if self.is_correct else '✗'})"


class ExamMCStudentAnswer(models.Model):
    """Student's selected answer for an MC problem"""
    exam_result = models.ForeignKey(ExamResult, on_delete=models.CASCADE, related_name='mc_student_answers')
    problem = models.ForeignKey(ExamMCProblem, on_delete=models.CASCADE, related_name='student_answers')
    selected_answer = models.ForeignKey(ExamMCAnswer, on_delete=models.CASCADE)
    is_correct = models.BooleanField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['exam_result', 'problem'],
                name='unique_exam_mc_answer_per_problem'
            )
        ]

    def __str__(self):
        return f"{self.exam_result.enrollment.student.user.username} - Problem {self.problem.id} ({'✓' if self.is_correct else '✗'})"


# ==============================================
# READING (Same structure as placement test)
# ==============================================

class ExamReadingPassage(models.Model):
    passage = models.TextField()
    exam = models.OneToOneField(Exam, on_delete=models.CASCADE, related_name='reading_passage')

    def __str__(self):
        return f"Reading Passage for {self.exam.name}"


class ExamReadingProblem(models.Model):
    """Reading problems for exams"""
    problem = models.CharField(max_length=200)
    passage = models.ForeignKey(ExamReadingPassage, on_delete=models.CASCADE, related_name="reading_problems")
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['order']

    def __str__(self):
        return f"Reading Problem {self.id}: {self.problem[:50]}..."


class ExamReadingAnswer(models.Model):
    """Possible answers for reading problems"""
    answer = models.CharField(max_length=500)
    reading_problem = models.ForeignKey(ExamReadingProblem, on_delete=models.CASCADE, related_name='answers')
    is_correct = models.BooleanField(default=False)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['order']

    def __str__(self):
        return f"Answer {self.id} ({'✓' if self.is_correct else '✗'})"


class ExamReadingStudentAnswer(models.Model):
    """Student's selected answer for a reading problem"""
    exam_result = models.ForeignKey(ExamResult, on_delete=models.CASCADE, related_name='reading_student_answers')
    reading_problem = models.ForeignKey(ExamReadingProblem, on_delete=models.CASCADE, related_name='student_answers')
    selected_answer = models.ForeignKey(ExamReadingAnswer, on_delete=models.CASCADE)
    is_correct = models.BooleanField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['exam_result', 'reading_problem'],
                name='unique_exam_reading_answer_per_problem'
            )
        ]

    def __str__(self):
        return f"{self.exam_result.enrollment.student.user.username} - Reading Problem {self.reading_problem.id} ({'✓' if self.is_correct else '✗'})"


# ==============================================
# WRITING (Same structure as placement test)
# ==============================================

class ExamWritingProblem(models.Model):
    """Writing prompt for exams"""
    problem = models.TextField()
    exam = models.OneToOneField(Exam, on_delete=models.CASCADE, related_name='writing_problem')

    def __str__(self):
        return f"Writing Problem for {self.exam.name}: {self.problem[:50]}..."


class ExamWritingStudentAnswer(models.Model):
    """Student's writing answer for exams"""
    exam_result = models.OneToOneField(ExamResult, on_delete=models.CASCADE, related_name='writing_student_answer')
    writing_problem = models.ForeignKey(ExamWritingProblem, on_delete=models.CASCADE, related_name='student_answers')
    writing_answer = models.TextField()
    ai_score = models.PositiveIntegerField(
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        null=True,
        blank=True
    )
    ai_feedback = models.TextField(null=True, blank=True)

    def __str__(self):
        return f"Writing Answer for {self.exam_result.enrollment.student.user.username} - Score: {self.ai_score}"


class ExamListeningPassage(models.Model):
    """Audio file for exam"""
    exam = models.OneToOneField(Exam, on_delete=models.CASCADE, related_name='listening_passage')
    audio_file = models.FileField(upload_to='exam_listening_audio/')
    title = models.CharField(max_length=200, blank=True, null=True)

    def __str__(self):
        return f"Listening for {self.exam.name}"


class ExamListeningProblem(models.Model):
    """Questions related to the audio"""
    listening_passage = models.ForeignKey(ExamListeningPassage, on_delete=models.CASCADE,
                                          related_name='listening_problems')
    problem = models.CharField(max_length=100)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['order']

    def __str__(self):
        return f"Listening Question {self.id}"


class ExamListeningAnswer(models.Model):
    """Options for listening questions"""
    listening_problem = models.ForeignKey(ExamListeningProblem, on_delete=models.CASCADE, related_name='answers')
    answer = models.CharField(max_length=500)
    is_correct = models.BooleanField(default=False)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['order']

    def __str__(self):
        return f"Answer {self.id} ({'✓' if self.is_correct else '✗'})"


class ExamListeningStudentAnswer(models.Model):
    """Student's selected answer for listening"""
    exam_result = models.ForeignKey(ExamResult, on_delete=models.CASCADE, related_name='listening_student_answers')
    listening_problem = models.ForeignKey(ExamListeningProblem, on_delete=models.CASCADE,
                                          related_name='student_answers')
    selected_answer = models.ForeignKey(ExamListeningAnswer, on_delete=models.CASCADE)
    is_correct = models.BooleanField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['exam_result', 'listening_problem'],
                name='unique_exam_listening_answer_per_problem'
            )
        ]

    def __str__(self):
        return f"{self.exam_result.enrollment.student.user.username} - Listening Q{self.listening_problem.id} ({'✓' if self.is_correct else '✗'})"


class Grade(models.Model):
    enrollment = models.OneToOneField(Enrollment, on_delete=models.CASCADE, related_name='grade')
    listening_grade = models.PositiveIntegerField(validators=[MinValueValidator(0), MaxValueValidator(100)])
    writing_grade = models.PositiveIntegerField(validators=[MinValueValidator(0), MaxValueValidator(100)])
    reading_grade = models.PositiveIntegerField(validators=[MinValueValidator(0), MaxValueValidator(100)])
    mc_grade = models.PositiveIntegerField(validators=[MinValueValidator(0), MaxValueValidator(100)])

    def __str__(self):
        return f"Grade for {self.enrollment.student.user.username} - {self.enrollment.classroom.level}"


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


class RequestPartner(models.Model):
    STATUS = [
        ("P", "Pending"),
        ("A", "Accepted"),
        ("C", "Cancelled"),
    ]

    student = models.OneToOneField(
        "Accounts.Student",
        on_delete=models.CASCADE,
        related_name="partner_request",
        null=True, blank=True
    )

    start_time = models.TimeField()
    end_time = models.TimeField()

    monday = models.BooleanField(default=False)
    tuesday = models.BooleanField(default=False)
    wednesday = models.BooleanField(default=False)
    thursday = models.BooleanField(default=False)
    friday = models.BooleanField(default=False)
    saturday = models.BooleanField(default=False)
    sunday = models.BooleanField(default=False)

    status = models.CharField(max_length=1, choices=STATUS, default="P")

    def __str__(self):
        return f"{self.student.user.username} - {self.get_status_display()}"


class PartnerGroup(models.Model):
    student1 = models.ForeignKey("Accounts.Student", on_delete=models.CASCADE, related_name="partner_group_as_1")
    student2 = models.ForeignKey("Accounts.Student", on_delete=models.CASCADE, related_name="partner_group_as_2")

    level = models.CharField(max_length=10)
    meeting_link = models.URLField()

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["student1", "student2"], name="unique_partner_group_students")
        ]

    def __str__(self):
        return f"{self.student1.user.username} & {self.student2.user.username}"