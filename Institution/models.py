import uuid

from django.core.exceptions import ValidationError
from django.db import models
from Accounts.models import Teacher, Student
from django.core.validators import MaxValueValidator, MinValueValidator


class PlacementTest(models.Model):
    """Template for a placement test - reusable across all students"""
    name = models.CharField(max_length=200, verbose_name='نام آزمون')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='تاریخ ساخت')
    is_active = models.BooleanField(default=True, verbose_name='فعال است؟')
    duration_minutes = models.PositiveIntegerField(default=70, verbose_name='مدت زمان (دقیقه)')

    class Meta:
        verbose_name = 'آزمون تعیین سطح'
        verbose_name_plural = 'آزمون‌های تعیین سطح'

    def __str__(self):
        return f"{self.name}"


class TestResult(models.Model):
    """Records when a student takes a placement test"""
    student = models.OneToOneField(Student, on_delete=models.CASCADE, related_name='test_result', verbose_name='دانش‌آموز')
    placement_test = models.ForeignKey(PlacementTest, on_delete=models.CASCADE, related_name='results', verbose_name='آزمون تعیین سطح')
    test_date = models.DateTimeField(auto_now_add=True, verbose_name='تاریخ آزمون')
    calculated_level = models.CharField(max_length=5, blank=True, verbose_name='سطح محاسبه‌شده')
    student_reading_score = models.FloatField(default=0, verbose_name='نمره خواندن')
    student_writing_score = models.FloatField(default=0, verbose_name='نمره نوشتن')
    student_listening_score = models.FloatField(default=0, verbose_name='نمره شنیدن')
    student_listening_level = models.CharField(null=True, blank=True,max_length=2, verbose_name='سطح شنیدن')
    student_writing_level = models.CharField(null=True, blank=True, max_length=2, verbose_name='سطح نوشتن')
    student_reading_level = models.CharField(null=True, blank=True, max_length=2, verbose_name='سطح خواندن')

    class Meta:
        verbose_name = 'نتیجه تعیین سطح'
        verbose_name_plural = 'نتایج تعیین سطح'

    def __str__(self):
        return f"{self.student.user.username} - {self.placement_test.name} ({self.test_date.date()})"

    @property
    def reading_score(self):
        """Count of correct Reading answers"""
        return self.reading_student_answers.filter(is_correct=True).count()

    @property
    def reading_count(self):
        """Number of Reading problems in this test"""
        return self.placement_test.reading_passage.reading_problems.count()


    @property
    def listening_score(self):
        return self.listening_student_answers.filter(is_correct=True).count()

    @property
    def listening_count(self):
        return self.placement_test.listening_passage.listening_problems.count()

    def calculate_weighted_score(self):
        """
        Normalize each component to 0..100, then apply weights:
          writing 40%, reading 30%, listening 30%
        Returns a number 0..100.
        """
        reading_pct = self.student_reading_score
        writing_pct = float(self.student_writing_score)
        listening_pct = self.student_listening_score

        weighted = (writing_pct * 0.40) + (reading_pct * 0.30) + (listening_pct * 0.30)
        return weighted

    def calculate_level(self, score):
        if score <= 25:
            return "A1"
        elif score <= 40:
            return "A2"
        elif score <= 60:
            return "B1"
        elif score <= 75:
            return "B2"
        elif score <= 90:
            return "C1"
        return "C2"

class ReadingPassage(models.Model):
    passage = models.TextField(verbose_name='متن')
    placement_test = models.OneToOneField(PlacementTest, on_delete=models.CASCADE, related_name='reading_passage', verbose_name='آزمون تعیین سطح')

    class Meta:
        verbose_name = 'متن درک مطلب'
        verbose_name_plural = 'متن‌های درک مطلب'

    def __str__(self):
        return self.passage

class ReadingProblem(models.Model):
    """Reading problems belong to a test template"""
    problem = models.CharField(max_length=200, verbose_name='صورت سوال')
    passage = models.ForeignKey(ReadingPassage, on_delete=models.CASCADE, related_name="reading_problems", verbose_name='متن')

    class Meta:
        verbose_name = 'سوال درک مطلب'
        verbose_name_plural = 'سوال‌های درک مطلب'

    def __str__(self):
        return f"Reading Problem {self.id}: {self.problem[:50]}..."


class ReadingAnswer(models.Model):
    """Possible answers for reading problems"""
    answer = models.CharField(max_length=500, verbose_name='متن گزینه')
    reading_problem = models.ForeignKey(ReadingProblem, on_delete=models.CASCADE, related_name='answers', verbose_name='سوال')
    is_correct = models.BooleanField(default=False, verbose_name='گزینه صحیح؟')

    class Meta:
        verbose_name = 'گزینه درک مطلب'
        verbose_name_plural = 'گزینه‌های درک مطلب'

    def __str__(self):
        return f"Answer {self.id} for Problem {self.reading_problem.id} ({'✓' if self.is_correct else '✗'})"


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



class WritingProblem(models.Model):
    """Writing prompt belongs to a test template"""
    problem = models.TextField(verbose_name='موضوع نوشتاری')
    placement_test = models.ForeignKey(PlacementTest, on_delete=models.CASCADE, related_name='writing_problems', verbose_name='آزمون تعیین سطح')

    class Meta:
        verbose_name = 'موضوع نوشتاری'
        verbose_name_plural = 'موضوع‌های نوشتاری'

    def __str__(self):
        return f"Writing Problem {self.id}: {self.problem[:50]}..."


class WritingStudentAnswer(models.Model):
    """Student's writing answer"""
    test_result = models.ForeignKey(TestResult, on_delete=models.CASCADE, related_name='writing_student_answers')
    writing_problem = models.ForeignKey(WritingProblem, on_delete=models.CASCADE, related_name='student_answers')
    writing_answer = models.TextField(null=True, blank=True)
    ai_score = models.FloatField(null=True, blank=True)
    ai_feedback = models.TextField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['test_result', 'writing_problem'], name='unique_writing_answer_per_problem')
        ]

    def __str__(self):
        return f"Writing Answer for {self.test_result.student.user.username} - Answer: {self.writing_answer}"


class ListeningPassage(models.Model):
    """
    One audio file per PlacementTest.
    """
    placement_test = models.OneToOneField(
        PlacementTest,
        on_delete=models.CASCADE,
        related_name='listening_passage',
        verbose_name='آزمون تعیین سطح',
    )
    audio_file = models.FileField(upload_to='listening_audio/', verbose_name='فایل صوتی')
    title = models.CharField(max_length=200, blank=True, null=True, verbose_name='عنوان')

    class Meta:
        verbose_name = 'فایل شنیداری'
        verbose_name_plural = 'فایل‌های شنیداری'

    def __str__(self):
        return f"Listening for {self.placement_test.name}"


class ListeningProblem(models.Model):
    """
    Questions related to the audio.
    """
    listening_passage = models.ForeignKey(
        ListeningPassage,
        on_delete=models.CASCADE,
        related_name='listening_problems',
        verbose_name='فایل شنیداری',
    )
    problem = models.CharField(max_length=100, verbose_name='صورت سوال')

    class Meta:
        verbose_name = 'سوال شنیداری'
        verbose_name_plural = 'سوال‌های شنیداری'

    def __str__(self):
        return f"Listening Question {self.id}"


class ListeningAnswer(models.Model):
    """
    Options for listening questions.
    """
    listening_problem = models.ForeignKey(
        ListeningProblem,
        on_delete=models.CASCADE,
        related_name='answers',
        verbose_name='سوال',
    )
    answer = models.CharField(max_length=500, verbose_name='متن گزینه')
    is_correct = models.BooleanField(default=False, verbose_name='گزینه صحیح؟')

    class Meta:
        verbose_name = 'گزینه شنیداری'
        verbose_name_plural = 'گزینه‌های شنیداری'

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
    DAYS_OF_WEEK = [
        ('saturday', 'شنبه'),
        ('sunday', 'یکشنبه'),
        ('monday', 'دوشنبه'),
        ('tuesday', 'سه‌شنبه'),
        ('wednesday', 'چهارشنبه'),
        ('thursday', 'پنج‌شنبه'),
        ('friday', 'جمعه'),
    ]

    teacher = models.ForeignKey(Teacher, on_delete=models.CASCADE, related_name='classes', verbose_name='مدرس')
    name = models.CharField(max_length=100, verbose_name='نام کلاس')
    start_date = models.DateField(verbose_name='تاریخ شروع')
    end_date = models.DateField(verbose_name='تاریخ پایان')
    exam_date = models.DateField(verbose_name='تاریخ آزمون پایانی')
    meeting_link = models.URLField(null=True, blank=True, verbose_name='لینک کلاس آنلاین')
    is_active = models.BooleanField(default=True, verbose_name='فعال است؟')
    capacity = models.PositiveIntegerField(verbose_name='ظرفیت کلاس')
    level = models.CharField(max_length=10, verbose_name='سطح زبان')
    sub_level = models.PositiveIntegerField(verbose_name='ترم')
    syllabus = models.CharField(null=True, blank=True, max_length=100, verbose_name='سرفصل درسی')
    days = models.JSONField(default=list, verbose_name='روزهای کلاس')
    time = models.TimeField(verbose_name='ساعت شروع کلاس')
    # Tuition in Toman. 0 = free (enrollment skips the payment step).
    price = models.PositiveIntegerField(default=0, verbose_name='شهریه (تومان)')

    class Meta:
        verbose_name = 'کلاس'
        verbose_name_plural = 'کلاس‌ها'

    def __str__(self):
        return f"{self.name} — سطح {self.level} ({'فعال' if self.is_active else 'غیرفعال'})"

    def get_days_display(self):
        day_names = dict(self.DAYS_OF_WEEK)
        return ', '.join([day_names.get(day, day) for day in self.days])


    def save(self, *args, **kwargs):
        if not self.meeting_link:
            meeting_id = uuid.uuid4().hex[:8]
            self.meeting_link = f"https://meet.jit.si/{meeting_id}"
        return super().save(*args,**kwargs)


class News(models.Model):
    classroom = models.ForeignKey(Class, on_delete=models.CASCADE, related_name='news', verbose_name='کلاس')
    content = models.CharField(max_length=100, verbose_name='متن اطلاعیه')
    written_date = models.DateField(verbose_name='تاریخ اطلاعیه')

    class Meta:
        verbose_name = 'اطلاعیه کلاس'
        verbose_name_plural = 'اطلاعیه‌های کلاس'


class Exam(models.Model):
    EXAM_TYPE_CHOICES = [('M', 'میان‌ترم'), ('F', 'پایان‌ترم')]
    classroom = models.ForeignKey(Class, on_delete=models.CASCADE, related_name='exams', verbose_name='کلاس')
    name = models.CharField(max_length=200, verbose_name='نام آزمون')
    exam_type = models.CharField(max_length=10, choices=EXAM_TYPE_CHOICES, verbose_name='نوع آزمون')
    scheduled_date = models.DateTimeField(null=True, blank=True, verbose_name='تاریخ و ساعت برگزاری')
    duration_minutes = models.PositiveIntegerField(default=90, verbose_name='مدت زمان (دقیقه)')
    is_active = models.BooleanField(default=True, verbose_name='فعال است؟')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='تاریخ ساخت')

    class Meta:
        verbose_name = 'آزمون میان‌ترم/پایان‌ترم'
        verbose_name_plural = 'آزمون‌های میان‌ترم و پایان‌ترم'
        constraints = [
            models.UniqueConstraint(fields=['classroom','exam_type'], name='unique_class_exam_type')
        ]

    def __str__(self):
        return f"{self.name} - {self.classroom.level} ({self.get_exam_type_display()})"


class Enrollment(models.Model):
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name='enrollments', verbose_name='دانش‌آموز')
    classroom = models.ForeignKey(Class, on_delete=models.CASCADE, related_name='enrollments', verbose_name='کلاس')
    enrolled_at = models.DateTimeField(auto_now_add=True, verbose_name='تاریخ ثبت‌نام')
    passed = models.BooleanField(default=False, verbose_name='قبول شده؟')

    @property
    def final_grade(self):
        """Final grade shown everywhere: 40% midterm + 60% final (0..100),
        plus the teacher-entered class-activity and extra points from Grade
        (which previously never counted anywhere), capped at 100."""
        # total_score is null until finalize_exam runs; an abandoned exam
        # must not crash the grade display.
        midterm = self.exam_results.filter(exam__exam_type='M',
                                           total_score__isnull=False).first()
        final = self.exam_results.filter(exam__exam_type='F',
                                         total_score__isnull=False).first()

        if midterm and final:
            base = (midterm.total_score * 0.4) + (final.total_score * 0.6)
        elif final:
            base = final.total_score
        elif midterm:
            base = midterm.total_score
        else:
            return None

        try:
            extra = self.grade.class_activity_grade + self.grade.teacher_extra_grade
        except Grade.DoesNotExist:
            extra = 0
        return min(100, base + extra)

    class Meta:
        verbose_name = 'ثبت‌نام دانش‌آموز'
        verbose_name_plural = 'دانش‌آموزان کلاس‌ها'
        constraints = [
            models.UniqueConstraint(fields=['student', 'classroom'], name='unique_student_enrollment')
        ]

    def __str__(self):
        return f"{self.student.user.username} - {self.classroom.level}"




class ExamResult(models.Model):
    """Records when a student takes a midterm or final"""
    enrollment = models.ForeignKey(Enrollment, on_delete=models.CASCADE, related_name='exam_results', verbose_name='ثبت‌نام دانش‌آموز')
    exam = models.ForeignKey(Exam, on_delete=models.CASCADE, related_name='results', verbose_name='آزمون')
    exam_date = models.DateTimeField(auto_now_add=True, verbose_name='تاریخ آزمون')

    # Normalized scores (0-100)
    student_mc_score = models.FloatField(default=0, verbose_name='نمره تستی')
    student_reading_score = models.FloatField(default=0, verbose_name='نمره خواندن')
    student_writing_score = models.FloatField(default=0, verbose_name='نمره نوشتن')
    student_listening_score = models.FloatField(default=0, verbose_name='نمره شنیدن')

    # Final grade (average of 4 skills)
    total_score = models.FloatField(null=True, blank=True, verbose_name='نمره کل')

    # Grading status
    is_graded = models.BooleanField(default=False, verbose_name='تصحیح شده؟')

    class Meta:
        verbose_name = 'نتیجه آزمون'
        verbose_name_plural = 'نتیجه آزمون‌ها'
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
        """Number of Reading problems in this exam (0 if the teacher built the
        exam without a reading section — the reverse OneToOne is then absent)."""
        if not hasattr(self.exam, 'reading_passage'):
            return 0
        return self.exam.reading_passage.reading_problems.count()

    @property
    def writing_score(self):
        """Return AI score for the writing answer (0..100)"""
        # NB: the reverse OneToOne raises ExamWritingStudentAnswer.DoesNotExist
        # (catching the placement-test sibling class here used to let it escape).
        try:
            ws = self.writing_student_answer
            return ws.ai_score or 0
        except ExamWritingStudentAnswer.DoesNotExist:
            return 0

    @property
    def listening_score(self):
        return self.listening_student_answers.filter(is_correct=True).count()

    @property
    def listening_count(self):
        if not hasattr(self.exam, 'listening_passage'):
            return 0
        return self.exam.listening_passage.listening_problems.count()

    def finalize_exam(self):
        """Calculate and store scores after exam submission.

        Skills are weighted MC 10% / reading 30% / listening 30% / writing 30%,
        but only over the sections the exam actually has. A teacher can build an
        exam without (say) a reading part, and the student must be scored out of
        the parts that exist — otherwise a missing 30% section would silently
        cap everyone's grade. For a full four-part exam the weights sum to 1.0,
        so this is identical to the old formula.
        """
        exam = self.exam
        parts = []
        if exam.mc_problems.exists():
            parts.append((self.student_mc_score, 0.1))
        if hasattr(exam, 'reading_passage'):
            parts.append((self.student_reading_score, 0.3))
        if hasattr(exam, 'listening_passage'):
            parts.append((self.student_listening_score, 0.3))
        if hasattr(exam, 'writing_problem'):
            parts.append((self.student_writing_score, 0.3))

        total_weight = sum(weight for _, weight in parts)
        self.total_score = (
            sum(score * weight for score, weight in parts) / total_weight
            if total_weight else 0
        )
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
    ai_score = models.FloatField(null=True, blank=True)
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
    enrollment = models.OneToOneField(Enrollment, on_delete=models.CASCADE, related_name='grade', verbose_name='ثبت‌نام دانش‌آموز')
    listening_grade = models.PositiveIntegerField(validators=[MinValueValidator(0), MaxValueValidator(20)], default=0, verbose_name='نمره شنیدن (از ۲۰)')
    writing_grade = models.PositiveIntegerField(validators=[MinValueValidator(0), MaxValueValidator(20)], default=0, verbose_name='نمره نوشتن (از ۲۰)')
    # 0..20 like every other skill: the scores UI and the 0.6/0.4 combine
    # formula both work on a 20-point scale (the old 30 cap was unreachable).
    reading_grade = models.PositiveIntegerField(validators=[MinValueValidator(0), MaxValueValidator(20)], default=0, verbose_name='نمره خواندن (از ۲۰)')
    mc_grade = models.PositiveIntegerField(validators=[MinValueValidator(0), MaxValueValidator(20)], default=0, verbose_name='نمره تستی (از ۲۰)')
    class_activity_grade = models.PositiveIntegerField(validators=[MinValueValidator(0), MaxValueValidator(10)], default=0, verbose_name='نمره فعالیت کلاسی (از ۱۰)')
    teacher_extra_grade = models.PositiveIntegerField(validators=[MinValueValidator(0), MaxValueValidator(5)], default=0, verbose_name='نمره تشویقی (از ۵)')

    class Meta:
        verbose_name = 'کارنامه'
        verbose_name_plural = 'کارنامه‌ها'

    def __str__(self):
        return f"Grade for {self.enrollment.student.user.username} - {self.enrollment.classroom.level}"

    def final_grade(self):
        return min(100, self.listening_grade + self.writing_grade + self.mc_grade + self.class_activity_grade + self.teacher_extra_grade + self.reading_grade)


class Attendance(models.Model):
    ATTENDANCE_CHOICES = [
        ('P', 'حاضر'),
        ('A', 'غایب'),
    ]

    enrollment = models.ForeignKey(Enrollment, on_delete=models.CASCADE, related_name='attendance_records', verbose_name='ثبت‌نام دانش‌آموز')
    date = models.DateField(verbose_name='تاریخ')
    status = models.CharField(max_length=10, choices=ATTENDANCE_CHOICES, default='P', verbose_name='وضعیت')
    marked_by = models.ForeignKey(Teacher, on_delete=models.SET_NULL, null=True, blank=True, verbose_name='ثبت‌کننده')
    marked_at = models.DateTimeField(auto_now_add=True, verbose_name='زمان ثبت')

    class Meta:
        verbose_name = 'حضور و غیاب'
        verbose_name_plural = 'حضور و غیاب'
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
        ("P", "در انتظار"),
        ("A", "پذیرفته‌شده"),
        ("C", "لغوشده"),
    ]

    student = models.OneToOneField(
        "Accounts.Student",
        on_delete=models.CASCADE,
        related_name="partner_request",
        null=True, blank=True,
        verbose_name='دانش‌آموز',
    )

    start_time = models.TimeField(verbose_name='از ساعت')
    end_time = models.TimeField(verbose_name='تا ساعت')

    monday = models.BooleanField(default=False, verbose_name='دوشنبه')
    tuesday = models.BooleanField(default=False, verbose_name='سه‌شنبه')
    wednesday = models.BooleanField(default=False, verbose_name='چهارشنبه')
    thursday = models.BooleanField(default=False, verbose_name='پنج‌شنبه')
    friday = models.BooleanField(default=False, verbose_name='جمعه')
    saturday = models.BooleanField(default=False, verbose_name='شنبه')
    sunday = models.BooleanField(default=False, verbose_name='یکشنبه')

    status = models.CharField(max_length=1, choices=STATUS, default="P", verbose_name='وضعیت')

    class Meta:
        verbose_name = 'درخواست هم‌تمرین'
        verbose_name_plural = 'درخواست‌های هم‌تمرین'

    def __str__(self):
        return f"{self.student.user.username} - {self.get_status_display()}"


class PartnerGroup(models.Model):
    student1 = models.ForeignKey("Accounts.Student", on_delete=models.CASCADE, related_name="partner_group_as_1", verbose_name='دانش‌آموز اول')
    student2 = models.ForeignKey("Accounts.Student", on_delete=models.CASCADE, related_name="partner_group_as_2", verbose_name='دانش‌آموز دوم')

    level = models.CharField(max_length=10, verbose_name='سطح زبان')
    meeting_link = models.URLField(verbose_name='لینک جلسه')

    created_at = models.DateTimeField(auto_now_add=True, verbose_name='تاریخ ایجاد')



    class Meta:
        verbose_name = 'گروه هم‌تمرین'
        verbose_name_plural = 'گروه‌های هم‌تمرین'
        constraints = [
            models.UniqueConstraint(fields=["student1", "student2"], name="unique_partner_group_students")
        ]

    def save(self, *args, **kwargs):
        # Normalize the pair ordering so (A,B) and (B,A) hit the same unique
        # constraint row instead of silently coexisting.
        if self.student1_id and self.student2_id and self.student1_id > self.student2_id:
            self.student1, self.student2 = self.student2, self.student1
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.student1.user.username} & {self.student2.user.username}"


class Payment(models.Model):
    """A tuition payment for enrolling in a class.

    The enrollment is only created once the payment reaches SUCCESS, so a
    student who abandons the gateway leaves a PENDING row and no seat taken.
    """
    STATUS = [
        ('P', 'در انتظار پرداخت'),
        ('S', 'پرداخت موفق'),
        ('F', 'ناموفق'),
    ]
    student = models.ForeignKey('Accounts.Student', on_delete=models.CASCADE, related_name='payments', verbose_name='دانش‌آموز')
    classroom = models.ForeignKey(Class, on_delete=models.SET_NULL, null=True, blank=True, related_name='payments', verbose_name='کلاس')
    amount = models.PositiveIntegerField(help_text='Toman', verbose_name='مبلغ (تومان)')
    status = models.CharField(max_length=1, choices=STATUS, default='P', verbose_name='وضعیت')
    gateway = models.CharField(max_length=20, default='mock', verbose_name='درگاه پرداخت')
    authority = models.CharField(max_length=64, blank=True, db_index=True, verbose_name='شناسه تراکنش')  # gateway token
    ref_id = models.CharField(max_length=64, blank=True, verbose_name='کد پیگیری')                    # settlement ref on success
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='تاریخ ایجاد')
    paid_at = models.DateTimeField(null=True, blank=True, verbose_name='تاریخ پرداخت')

    class Meta:
        verbose_name = 'پرداخت'
        verbose_name_plural = 'پرداخت‌ها'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.student.user.username} - {self.amount} ({self.get_status_display()})"