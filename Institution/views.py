import json
import logging
import re
import uuid
from datetime import datetime, date, timedelta

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Q, Count
from django.http import HttpResponse, Http404, JsonResponse
from django.shortcuts import render, get_object_or_404, redirect
from django.urls import reverse
from django.contrib.auth.decorators import login_required
from django.utils import timezone
from django.contrib import messages
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from Accounts.models import User
from Institution.forms import RequestPartnerForm
from Institution.models import *
from Institution.payments import get_gateway
from Institution.notifications import send_sms
from api.main import evaluate_writing
from django.contrib.auth import update_session_auth_hash

logger = logging.getLogger(__name__)


# Create your views here.

_PY_WEEKDAY_TO_DAY = {
    5: 'saturday', 6: 'sunday', 0: 'monday', 1: 'tuesday',
    2: 'wednesday', 3: 'thursday', 4: 'friday',
}
JOIN_OPENS_BEFORE = timedelta(minutes=15)
SESSION_LENGTH = timedelta(hours=2)


def class_can_join_now(classroom, now):
    """True when there is a session today and 'now' is within the join window
    (opens 15 min before the start time, closes 2h after). Keeps the Jitsi
    'join' button from being a permanently-live link."""
    if not classroom or not classroom.time:
        return False
    if _PY_WEEKDAY_TO_DAY.get(now.weekday()) not in (classroom.days or []):
        return False
    start = now.replace(hour=classroom.time.hour, minute=classroom.time.minute,
                        second=0, microsecond=0)
    return (start - JOIN_OPENS_BEFORE) <= now <= (start + SESSION_LENGTH)


def _owned_test_result(request, test_result_id):
    """Fetch a placement TestResult, enforcing that it belongs to the requester.

    Every test-taking endpoint takes a sequential integer id; without this
    check any logged-in user could read or submit into another student's test.
    """
    user = request.user
    if user.user_type != 'S':
        raise PermissionDenied("Permission Denied")
    test_result = get_object_or_404(TestResult, id=test_result_id)
    if test_result.student != user.student_profile:
        raise PermissionDenied("Permission Denied")
    return test_result


def _owned_exam_result(request, exam_result_id):
    """Fetch an ExamResult, enforcing that it belongs to the requester."""
    user = request.user
    if user.user_type != 'S':
        raise PermissionDenied("Permission Denied")
    exam_result = get_object_or_404(ExamResult, id=exam_result_id)
    if exam_result.enrollment.student != user.student_profile:
        raise PermissionDenied("Permission Denied")
    return exam_result


@never_cache
def home(request):
    # never_cache: the header and hero CTA are role-aware, so a cached copy
    # rendered for a logged-in visitor must never be served to a logged-out one.
    user = request.user

    # Live "open for enrollment" strip: real classes with free seats (marketing
    # section for guests, shortcut for students). Hidden entirely when empty.
    open_classes = []
    for classroom in (Class.objects.filter(is_active=True)
                      .annotate(enrolled=Count('enrollments'))
                      .select_related('teacher__user')
                      .order_by('start_date')[:6]):
        seats_left = classroom.capacity - classroom.enrolled
        if seats_left <= 0:
            continue
        teacher_name = classroom.teacher.user.get_full_name().strip() or classroom.teacher.user.username
        open_classes.append({
            'name': classroom.name,
            'level': classroom.level,
            'teacher': teacher_name,
            'days': classroom.get_days_display(),
            'time': classroom.time.strftime('%H:%M'),
            'seats_left': seats_left,
        })
        if len(open_classes) == 3:
            break

    return render(request, 'home.html', {'user': user, 'open_classes': open_classes})


@login_required(login_url='accounts:login')
def display_writing_problems(request):
    user = request.user
    if user.user_type !='S':
        raise PermissionDenied("Permission Denied")

    student = user.student_profile

    test_result = TestResult.objects.filter(student=student).first()

    if test_result:
        return redirect('institution:display_level')

    placement_test = PlacementTest.objects.filter(is_active=True).order_by('?').first()
    if not placement_test:
        raise Http404("آزمون تعیین سطح فعالی موجود نیست.")

    test_result = TestResult.objects.create(
        student=student,
        placement_test=placement_test
    )

    if test_result.student != student:
        raise PermissionDenied("Permission Denied")

    problems = test_result.placement_test.writing_problems.all()
    return render(
        request,
        'writing_problems.html',
      {
        'problems': problems,
        'test_result': test_result,
        'remaining_seconds': placement_test.duration_minutes * 60
      }
    )


@login_required(login_url='accounts:login')
def submit_writing_answer(request, test_result_id):

    if request.method != 'POST':
        return HttpResponse('Invalid request.')

    test_result = _owned_test_result(request, test_result_id)

    placement_test = test_result.placement_test

    deadline = test_result.test_date + timedelta(minutes=placement_test.duration_minutes)
    if timezone.now() > deadline:
        return redirect('institution:display_level')

    problems = placement_test.writing_problems.all()

    # Keep questions and answers index-aligned: only answered problems are sent to
    # the evaluator, and we pass the prompt text (not the model instance).
    questions = []
    answers = []

    for problem in problems:
        answer = request.POST.get(f'problem_{problem.id}')
        if not answer:
            continue
        questions.append(problem.problem)
        answers.append(answer)
        WritingStudentAnswer.objects.create(
            test_result=test_result,
            writing_problem=problem,
            writing_answer=answer,
        )

    if answers:
        try:
            score, level, feedback = evaluate_writing(questions, answers)
            # Persist the examiner's feedback so the student can see WHY (not
            # just a number). Applied to every answer row for this section.
            if feedback:
                test_result.writing_student_answers.update(ai_feedback=feedback)
        except Exception:
            # The AI grader must never cost the student their one placement
            # attempt: log it, keep the stored answers for manual review, and
            # let the test continue (reading/listening still count).
            logger.exception("Writing evaluation failed for test_result %s", test_result_id)
            test_result.writing_student_answers.update(ai_feedback='evaluation-failed')
            score, level = 0, None
    else:
        score, level = 0, test_result.calculate_level(0)
    test_result.student_writing_level = level
    test_result.student_writing_score = score
    test_result.save()
    return redirect('institution:display_reading_problems', test_result_id=test_result_id)


@login_required(login_url='accounts:login')
def display_reading_problems(request, test_result_id):
    user = request.user
    if user.user_type != 'S':
        raise PermissionDenied("Permission Denied")

    test_result = get_object_or_404(TestResult, id=test_result_id)
    student = user.student_profile

    if test_result.student != student:
        raise PermissionDenied("Permission Denied")

    # Calculate deadline and remaining time
    deadline = test_result.test_date + timedelta(minutes=test_result.placement_test.duration_minutes)
    now = timezone.now()

    # Check if already past deadline
    if now > deadline:
        return redirect('institution:display_level')

    # Calculate remaining seconds (same as listening test)
    remaining_seconds = int((deadline - now).total_seconds())
    if remaining_seconds < 0:
        remaining_seconds = 0

    passage = test_result.placement_test.reading_passage
    problems = passage.reading_problems.prefetch_related('answers')

    # Prepare problems data for JavaScript
    problems_data = []
    for problem in problems:
        answers_data = []
        for answer in problem.answers.all():
            answers_data.append({
                'id': answer.id,
                'text': answer.answer
            })

        problems_data.append({
            'id': problem.id,
            'question': problem.problem,
            'answers': answers_data
        })

    return render(
        request,
        'reading_problems.html',
        {
            'passage': passage,
            'test_result': test_result,
            'problems': problems,
            'problems_data': problems_data,
            'remaining_seconds': remaining_seconds
        }
    )


@login_required(login_url='accounts:login')
def submit_reading_answers(request, test_result_id):
    if request.method != 'POST':
        return HttpResponse('Invalid request.', status=405)

    user = request.user
    if user.user_type != 'S':
        raise PermissionDenied("Permission Denied")

    test_result = get_object_or_404(TestResult, id=test_result_id)
    student = user.student_profile

    if test_result.student != student:
        raise PermissionDenied("Permission Denied")

    placement_test = test_result.placement_test

    deadline = test_result.test_date + timedelta(minutes=placement_test.duration_minutes)
    if timezone.now() > deadline:
        return redirect('institution:display_level')

    # Get all problems
    problems = placement_test.reading_passage.reading_problems.all()

    # Process answers (allow unanswered questions)
    for problem in problems:
        selected_answer_id = request.POST.get(f"problem_{problem.id}")
        if selected_answer_id:  # Only save if answered
            try:
                selected = ReadingAnswer.objects.get(id=selected_answer_id)

                # Use get_or_create to prevent duplicates on re-submission
                ReadingStudentAnswer.objects.get_or_create(
                    test_result=test_result,
                    reading_problem=problem,
                    defaults={
                        'selected_answer': selected,
                        'is_correct': selected.is_correct
                    }
                )
            except ReadingAnswer.DoesNotExist:
                continue

    # Update score
    test_result.student_reading_score = (
            test_result.reading_score / test_result.reading_count * 100) if test_result.reading_count > 0 else 0
    test_result.student_reading_level = test_result.calculate_level(test_result.student_reading_score)
    test_result.save()

    # Redirect to results page (same pattern as listening test)
    return redirect('institution:display_listening_problems', test_result_id=test_result_id)


@login_required(login_url='accounts:login')
def display_listening_problems(request, test_result_id):
    user = request.user
    student = user.student_profile

    test_result = get_object_or_404(TestResult, id=test_result_id)

    if test_result.student != student:
        raise PermissionDenied("Permission Denied")

    if user.user_type != 'S':
        raise PermissionDenied("Permission Denied")

    passage = test_result.placement_test.listening_passage
    problems = passage.listening_problems.all()

    # Calculate remaining time
    placement_test = test_result.placement_test
    deadline = test_result.test_date + timedelta(minutes=placement_test.duration_minutes)
    remaining_seconds = int((deadline - timezone.now()).total_seconds())

    # If time is up, redirect immediately
    if remaining_seconds <= 0:
        return redirect('institution:display_level')

    return render(
        request,
        'listening_problems.html',
        {
            'passage': passage,
            'test_result': test_result,
            'problems': problems,
            'remaining_seconds': remaining_seconds,
        }
    )


@login_required(login_url='accounts:login')
def submit_listening_answers(request, test_result_id):
    if request.method != 'POST':
        return HttpResponse('Invalid request.')

    test_result = _owned_test_result(request, test_result_id)
    placement_test = test_result.placement_test

    deadline = test_result.test_date + timedelta(minutes=placement_test.duration_minutes)
    if timezone.now() > deadline:
        return redirect('institution:display_level')

    problems = test_result.placement_test.listening_passage.listening_problems.all()

    for problem in problems:
        selected_answer_id = request.POST.get(f'problem_{problem.id}')
        if selected_answer_id:
            try:
                selected = ListeningAnswer.objects.get(id=selected_answer_id)
            except ListeningAnswer.DoesNotExist:
                continue

            # get_or_create avoids IntegrityError on re-submission (unique per problem)
            ListeningStudentAnswer.objects.get_or_create(
                test_result=test_result,
                listening_problem=problem,
                defaults={'selected_answer': selected, 'is_correct': selected.is_correct},
            )

    test_result.student_listening_score = (
                test_result.listening_score / test_result.listening_count * 100) if test_result.listening_count > 0 else 0
    test_result.student_listening_level = test_result.calculate_level(test_result.student_listening_score)
    test_result.save()

    return redirect('institution:display_level')


# Order a student steps through when taking a midterm/final. A teacher can
# build an exam without some parts, so the flow must skip any missing section
# (and still finalize at the end) instead of 500ing on a reverse one-to-one
# (reading_passage / writing_problem / listening_passage) that isn't there.
_EXAM_FLOW = ('mc', 'reading', 'writing', 'listening')

_EXAM_SECTION_URL = {
    'reading': 'institution:display_exam_reading_problems',
    'writing': 'institution:display_exam_writing_problems',
    'listening': 'institution:display_exam_listening_problems',
}


def _exam_has_section(exam, name):
    """Whether this exam actually contains the given skill section."""
    if name == 'mc':
        return exam.mc_problems.exists()
    if name == 'reading':
        return hasattr(exam, 'reading_passage')
    if name == 'writing':
        return hasattr(exam, 'writing_problem')
    if name == 'listening':
        return hasattr(exam, 'listening_passage')
    return False


def _advance_exam(exam_result, after):
    """Send the student to the next section that exists after `after`. When no
    section remains, finalize the exam and return to the dashboard (so an exam
    whose last part is missing still gets graded)."""
    exam = exam_result.exam
    for name in _EXAM_FLOW[_EXAM_FLOW.index(after) + 1:]:
        if _exam_has_section(exam, name):
            return redirect(_EXAM_SECTION_URL[name], exam_result_id=exam_result.id)
    exam_result.finalize_exam()
    return redirect('institution:student_dashboard')


@login_required(login_url='accounts:login')
def display_exam_mc_problems(request, exam_id):
    user = request.user

    if user.user_type != 'S':
        raise PermissionDenied("Permission Denied")

    exam = get_object_or_404(Exam, id=exam_id, is_active=True)
    student = user.student_profile

    # Get student's enrollment for this exam's level
    enrollment = get_object_or_404(Enrollment, student=student, classroom=exam.classroom)

    # Get or create exam result
    exam_result, created = ExamResult.objects.get_or_create(
        enrollment=enrollment,
        exam=exam
    )

    if not created:
        raise PermissionDenied("شما قبلا آزمون را گذرانده اید")

    # Get MC problems for this exam
    problems = exam.mc_problems.all()

    # Calculate remaining time
    if not exam.scheduled_date:
        # An unscheduled exam has no deadline to compute; adding to None 500s.
        return redirect('institution:student_dashboard')
    deadline = exam.scheduled_date + timedelta(minutes=exam.duration_minutes)
    now = timezone.now()
    remaining_seconds = max(0, int((deadline - now).total_seconds()))

    # Redirect if time is up
    if remaining_seconds <= 0:
        return redirect('institution:student_dashboard')

    # A teacher may build an exam with no multiple-choice part — go straight to
    # the first section that exists instead of showing an empty MC page.
    if not exam.mc_problems.exists():
        return _advance_exam(exam_result, 'mc')

    return render(
        request,
        'exam_mc_problems.html',
        {
            'problems': problems,
            'exam_result': exam_result,
            'exam': exam,
            'remaining_seconds': remaining_seconds,
        }
    )


@login_required(login_url='accounts:login')
def submit_exam_mc_answers(request, exam_result_id):
    if request.method != "POST":
        return HttpResponse("Invalid request.")

    exam_result = _owned_exam_result(request, exam_result_id)
    exam = exam_result.exam

    # Check deadline
    if not exam.scheduled_date:
        # An unscheduled exam has no deadline to compute; adding to None 500s.
        return redirect('institution:student_dashboard')
    deadline = exam.scheduled_date + timedelta(minutes=exam.duration_minutes)
    if timezone.now() > deadline:
        return redirect('institution:student_dashboard')

    problems = exam.mc_problems.all()

    for problem in problems:
        selected_answer_id = request.POST.get(f"problem_{problem.id}")
        if selected_answer_id:
            selected = ExamMCAnswer.objects.filter(id=selected_answer_id).first()

            if selected:
                ExamMCStudentAnswer.objects.update_or_create(
                    exam_result=exam_result,
                    problem=problem,
                    defaults={
                        'selected_answer': selected,
                        'is_correct': selected.is_correct
                    }
                )

    # Recalculate score
    exam_result.student_mc_score = (
        exam_result.mc_score / exam_result.mc_count * 100
    ) if exam_result.mc_count > 0 else 0
    exam_result.save()

    return _advance_exam(exam_result, 'mc')


@login_required(login_url='accounts:login')
def display_exam_reading_problems(request, exam_result_id):
    exam_result = _owned_exam_result(request, exam_result_id)
    exam = exam_result.exam
    # This exam may have no reading part; skip to the next existing section.
    if not hasattr(exam, 'reading_passage'):
        return _advance_exam(exam_result, 'reading')
    passage = exam.reading_passage
    problems = passage.reading_problems.prefetch_related('answers')

    # Calculate remaining time
    if not exam.scheduled_date:
        # An unscheduled exam has no deadline to compute; adding to None 500s.
        return redirect('institution:student_dashboard')
    deadline = exam.scheduled_date + timedelta(minutes=exam.duration_minutes)
    now = timezone.now()
    remaining_seconds = max(0, int((deadline - now).total_seconds()))

    # Redirect if time is up
    if remaining_seconds <= 0:
        return redirect('institution:student_dashboard')

    # Serialize problems with their answers
    problems_data = []
    for problem in problems:
        problems_data.append({
            'id': problem.id,
            'question': problem.problem,
            'answers': [
                {
                    'id': answer.id,
                    'text': answer.answer
                }
                for answer in problem.answers.all()
            ]
        })

    return render(
        request,
        'exam_reading_problems.html',
        {
            'passage': passage,
            'exam_result': exam_result,
            'problems_data': problems_data,
            'remaining_seconds': remaining_seconds,
        }
    )


@login_required(login_url='accounts:login')
def submit_exam_reading_answers(request, exam_result_id):
    if request.method != 'POST':
        return HttpResponse('Invalid request.')

    exam_result = _owned_exam_result(request, exam_result_id)
    exam = exam_result.exam

    # Check deadline
    if not exam.scheduled_date:
        # An unscheduled exam has no deadline to compute; adding to None 500s.
        return redirect('institution:student_dashboard')
    deadline = exam.scheduled_date + timedelta(minutes=exam.duration_minutes)
    if timezone.now() > deadline:
        return redirect('institution:student_dashboard')

    # Defensive: a POST for a section this exam doesn't have just moves on.
    if not hasattr(exam, 'reading_passage'):
        return _advance_exam(exam_result, 'reading')

    problems = exam.reading_passage.reading_problems.all()

    for problem in problems:
        selected_answer_id = request.POST.get(f"problem_{problem.id}")
        if selected_answer_id:
            selected = ExamReadingAnswer.objects.filter(id=selected_answer_id).first()

            if selected:
                ExamReadingStudentAnswer.objects.update_or_create(
                    exam_result=exam_result,
                    reading_problem=problem,
                    defaults={
                        'selected_answer': selected,
                        'is_correct': selected.is_correct
                    }
                )

    # Recalculate score
    exam_result.student_reading_score = (
        exam_result.reading_score / exam_result.reading_count * 100
    ) if exam_result.reading_count > 0 else 0
    exam_result.save()

    return _advance_exam(exam_result, 'reading')

@login_required(login_url='accounts:login')
def display_exam_writing_problem(request, exam_result_id):
    exam_result = _owned_exam_result(request, exam_result_id)
    exam = exam_result.exam
    # This exam may have no writing part; skip to the next existing section.
    if not hasattr(exam, 'writing_problem'):
        return _advance_exam(exam_result, 'writing')
    problem = exam.writing_problem

    # Calculate remaining time
    if not exam.scheduled_date:
        # An unscheduled exam has no deadline to compute; adding to None 500s.
        return redirect('institution:student_dashboard')
    deadline = exam.scheduled_date + timedelta(minutes=exam.duration_minutes)
    now = timezone.now()
    remaining_seconds = max(0, int((deadline - now).total_seconds()))

    # Redirect if time is up
    if remaining_seconds <= 0:
        return redirect('institution:student_dashboard')

    return render(
        request,
        'exam_writing_problem.html',
        {
            'problem': problem,
            'exam_result': exam_result,
            'remaining_seconds': remaining_seconds,
        }
    )


@login_required(login_url='accounts:login')
def submit_exam_writing_answer(request, exam_result_id):
    if request.method != 'POST':
        return HttpResponse('Invalid request.')

    exam_result = _owned_exam_result(request, exam_result_id)
    exam = exam_result.exam

    # Check deadline
    if not exam.scheduled_date:
        # An unscheduled exam has no deadline to compute; adding to None 500s.
        return redirect('institution:student_dashboard')
    deadline = exam.scheduled_date + timedelta(minutes=exam.duration_minutes)
    if timezone.now() > deadline:
        return redirect('institution:student_dashboard')

    # Defensive: a POST for a section this exam doesn't have just moves on.
    if not hasattr(exam, 'writing_problem'):
        return _advance_exam(exam_result, 'writing')

    writing_answer = request.POST.get('writing_answer', '').strip()

    # Only create answer if there's content
    if writing_answer:
        ExamWritingStudentAnswer.objects.update_or_create(
            exam_result=exam_result,
            writing_problem=exam.writing_problem,
            defaults={'writing_answer': writing_answer}
        )

    return _advance_exam(exam_result, 'writing')


@login_required(login_url='accounts:login')
def display_exam_listening_problems(request, exam_result_id):
    exam_result = _owned_exam_result(request, exam_result_id)
    exam = exam_result.exam
    # No listening part means this is the end of the flow: _advance_exam finds
    # nothing after 'listening', so it finalizes and returns to the dashboard.
    if not hasattr(exam, 'listening_passage'):
        return _advance_exam(exam_result, 'listening')
    passage = exam.listening_passage
    problems = passage.listening_problems.all()

    # Calculate remaining time
    if not exam.scheduled_date:
        # An unscheduled exam has no deadline to compute; adding to None 500s.
        return redirect('institution:student_dashboard')
    deadline = exam.scheduled_date + timedelta(minutes=exam.duration_minutes)
    now = timezone.now()
    remaining_seconds = max(0, int((deadline - now).total_seconds()))

    # Redirect if time is up
    if remaining_seconds <= 0:
        return redirect('institution:student_dashboard')

    return render(
        request,
        'exam_listening_problems.html',
        {
            'passage': passage,
            'problems': problems,
            'exam_result': exam_result,
            'remaining_seconds': remaining_seconds,
        }
    )


@login_required(login_url='accounts:login')
def submit_exam_listening_answers(request, exam_result_id):
    if request.method != 'POST':
        return HttpResponse('Invalid request.')

    exam_result = _owned_exam_result(request, exam_result_id)
    exam = exam_result.exam

    # Check deadline
    if not exam.scheduled_date:
        # An unscheduled exam has no deadline to compute; adding to None 500s.
        return redirect('institution:student_dashboard')
    deadline = exam.scheduled_date + timedelta(minutes=exam.duration_minutes)
    if timezone.now() > deadline:
        return redirect('institution:student_dashboard')

    # Defensive: a POST for a section this exam doesn't have just moves on
    # (which, for the last section, finalizes the exam).
    if not hasattr(exam, 'listening_passage'):
        return _advance_exam(exam_result, 'listening')

    problems = exam.listening_passage.listening_problems.all()

    for problem in problems:
        selected_answer_id = request.POST.get(f'problem_{problem.id}')
        if selected_answer_id:
            selected = ExamListeningAnswer.objects.filter(id=selected_answer_id).first()

            if selected:
                ExamListeningStudentAnswer.objects.update_or_create(
                    exam_result=exam_result,
                    listening_problem=problem,
                    defaults={
                        'selected_answer': selected,
                        'is_correct': selected.is_correct
                    }
                )

    # Recalculate score
    exam_result.student_listening_score = (
        exam_result.listening_score / exam_result.listening_count * 100
    ) if exam_result.listening_count > 0 else 0
    exam_result.save()

    # Listening is the last section; _advance_exam finalizes and returns home.
    return _advance_exam(exam_result, 'listening')

@login_required(login_url='accounts:login')
def student_dashboard(request):
    user = request.user
    if user.user_type != 'S':
        raise PermissionDenied('Permission Denied')

    student = user.student_profile

    if not student.current_level:
        return redirect('institution:student_profile')

    enrollment = student.enrollments.filter(classroom__is_active=True).first()
    # Must not be named `request` — that shadows the HttpRequest both in this
    # function (breaking render()) and inside the templates.
    partner_request = RequestPartner.objects.filter(student=student).first()

    if enrollment:
        classroom = enrollment.classroom

    elif not enrollment:
        classes = Class.objects.filter(
            Q(is_active=True) & Q(level=student.current_level) & Q(sub_level=student.sub_level))
        return render(request, 'student_dashboard_2.html',
                      {'classes': classes, 'student': student, 'partner_request': partner_request})

    attendance_records = []
    if enrollment:
        attendance_records = enrollment.attendance_records.all()

    news = News.objects.filter(classroom=classroom).all()
    # Find the exam whose live window (scheduled_date .. +duration) contains now.
    # Computed in Python against timezone.now() (UTC-aware) so it matches how the
    # exam-taking views check the deadline. The old SQL DATEADD/Now() version used
    # SQL Server's CURRENT_TIMESTAMP (server-local time), which is offset from the
    # UTC-stored scheduled_date, so the exam never showed during its real window.
    now = timezone.now()
    exams = None
    for _exam in Exam.objects.filter(classroom=classroom, is_active=True):
        if not _exam.scheduled_date:
            continue
        deadline = _exam.scheduled_date + timedelta(minutes=_exam.duration_minutes)
        if _exam.scheduled_date <= now < deadline:
            exams = _exam
            break

    # The template must not offer the exam entry link when the student already
    # has a result: display_exam_mc_problems raises PermissionDenied on retake.
    exam_taken = False
    if exams:
        exam_taken = ExamResult.objects.filter(enrollment=enrollment, exam=exams).exists()

    # Grades card: finalized exam totals + the combined final grade
    midterm_result = enrollment.exam_results.filter(
        exam__exam_type='M', total_score__isnull=False).first()
    final_result = enrollment.exam_results.filter(
        exam__exam_type='F', total_score__isnull=False).first()

    # Attendance rate = present / sessions the teacher has marked so far.
    # (The old "course progress" bar was just elapsed calendar time between the
    # class start/end dates — it read 100% for any ended class and reflected
    # nothing the student did, so it's replaced by this real signal.)
    attended_count = sum(1 for a in attendance_records if a.status == 'P')
    marked_sessions = len(attendance_records)
    attendance_rate = round(attended_count / marked_sessions * 100) if marked_sessions else 0

    # Prepare weekly schedule data
    DAYS_OF_WEEK = [
        ('saturday', 'شنبه', 1),
        ('sunday', 'یکشنبه', 2),
        ('monday', 'دوشنبه', 3),
        ('tuesday', 'سه‌شنبه', 4),
        ('wednesday', 'چهارشنبه', 5),
        ('thursday', 'پنج‌شنبه', 6),
        ('friday', 'جمعه', 7),
    ]

    weekly_schedule = []
    classroom_days = classroom.days if classroom.days else []

    for day_en, day_fa, day_num in DAYS_OF_WEEK:
        weekly_schedule.append({
            'day_num': day_num,
            'day_name': day_fa,
            'has_session': day_en in classroom_days,
            'time': classroom.time.strftime('%H:%M') if day_en in classroom_days else None
        })

    return render(
        request,
        'student_dashboard.html',
        {
            'student': student,
            'classroom': classroom,
            'enrollment': enrollment,
            'attendance_records': attendance_records,
            'news': news,
            'exam': exams,
            'exam_taken': exam_taken,
            'midterm_result': midterm_result,
            'final_result': final_result,
            'final_grade': enrollment.final_grade,
            'count': attended_count,
            'attendance_rate': attendance_rate,
            'weekly_schedule': weekly_schedule,
            'partner_request': partner_request,
            'can_join_now': class_can_join_now(classroom, timezone.localtime()),
        }
    )

@login_required(login_url='accounts:login')
def teacher_dashboard(request):
    """Aggregate dashboard across all of the teacher's active classes."""
    user = request.user
    if user.user_type != 'T':
        raise PermissionDenied("Permission Denied")

    teacher = user.teacher_profile
    today = datetime.now().date()

    PYTHON_TO_PERSIAN = {
        5: 'saturday', 6: 'sunday', 0: 'monday', 1: 'tuesday',
        2: 'wednesday', 3: 'thursday', 4: 'friday',
    }
    today_persian = PYTHON_TO_PERSIAN.get(today.weekday())

    active_classes = list(
        Class.objects.filter(teacher=teacher, is_active=True)
        .annotate(student_count=Count('enrollments'))
    )

    total_weekly_hours = sum(len(c.days) * 2 for c in active_classes)
    total_students = Enrollment.objects.filter(
        classroom__teacher=teacher,
        classroom__is_active=True
    ).values('student').distinct().count()

    today_sessions = sorted(
        (
            {
                'id': c.id,
                'name': c.name,
                'level': c.level,
                'time': c.time.strftime('%H:%M'),
                'student_count': c.student_count,
                'meeting_link': c.meeting_link,
            }
            for c in active_classes if today_persian in c.days
        ),
        key=lambda s: s['time'],
    )

    context = {
        'sessions_today': len(today_sessions),
        'weekly_hours': total_weekly_hours,
        'total_students': total_students,
        'total_active': len(active_classes),
        'today_sessions': today_sessions,
    }
    return render(request, 'teacher_dashboard.html', context)


@login_required(login_url='accounts:login')
def teacher_payouts(request):
    """Payable earnings per class = delivered sessions x 2h x hourly_rate.

    A "delivered session" is a distinct date on which the teacher marked
    attendance for that class, so payout tracks real teaching, not the schedule."""
    user = request.user
    if user.user_type != 'T':
        raise PermissionDenied("Permission Denied")

    teacher = user.teacher_profile
    rate = teacher.hourly_rate or 0
    SESSION_HOURS = 2

    rows = []
    total = 0
    for classroom in Class.objects.filter(teacher=teacher).order_by('-is_active', 'name'):
        sessions = (Attendance.objects
                    .filter(enrollment__classroom=classroom)
                    .values('date').distinct().count())
        hours = sessions * SESSION_HOURS
        payable = hours * float(rate)
        total += payable
        rows.append({
            'name': classroom.name,
            'level': classroom.level,
            'is_active': classroom.is_active,
            'sessions': sessions,
            'hours': hours,
            'payable': payable,
        })

    return render(request, 'teacher_payouts.html', {
        'rows': rows,
        'total': total,
        'hourly_rate': rate,
        'card_number': teacher.card_number,
    })


@login_required(login_url='accounts:login')
def get_student_scores(request, student_id, class_id):
    """API to fetch initial scores for the form"""
    if request.user.user_type != 'T':
        raise PermissionDenied("Permission Denied")

    try:
        enrollment = get_object_or_404(
            Enrollment,
            student_id=student_id,
            classroom_id=class_id
        )

        # Only the teacher who owns this class may view or edit its scores
        if enrollment.classroom.teacher != request.user.teacher_profile:
            raise PermissionDenied("Permission Denied")

        # Handle POST request for saving scores
        if request.method == 'POST':
            return update_student_score(request, enrollment)

        # GET request - show the form
        grade, _ = Grade.objects.get_or_create(enrollment=enrollment)
        midterm = enrollment.exam_results.filter(exam__exam_type='M').first()
        final = enrollment.exam_results.filter(exam__exam_type='F').first()

        data = {
            'student_name': enrollment.student.user.get_full_name() or enrollment.student.user.username,
            'classroom_name': enrollment.classroom.level,
            'mid_reading': midterm.student_reading_score / 5 if midterm else None,
            'mid_writing': midterm.student_writing_score / 5 if midterm else None,
            'mid_listening': midterm.student_listening_score / 5 if midterm else None,
            'mid_test': midterm.student_mc_score / 5 if midterm else None,
            'final_reading': final.student_reading_score / 5 if final else None,
            'final_writing': final.student_writing_score / 5 if final else None,
            'final_listening': final.student_listening_score / 5 if final else None,
            'final_test': final.student_mc_score / 5 if final else None,
            'class_activity': grade.class_activity_grade if grade.class_activity_grade > 0 else None,
            'teacher_extra': grade.teacher_extra_grade if grade.teacher_extra_grade > 0 else None,
        }

        return render(request, 'student_scores.html', {
            'data': data,
            'has_midterm': midterm is not None,
            'has_final': final is not None,
            'student_id': student_id,
            'class_id': class_id
        })

    except Enrollment.DoesNotExist:
        return JsonResponse({
            'success': False,
            'message': 'ثبت‌نام این دانش‌آموز در این کلاس یافت نشد'
        }, status=404)


def update_student_score(request, enrollment):
    """Handle form POST data.

    Internal helper — NOT a URL view. It is only ever called by
    ``get_student_scores`` after that view has verified the requester is the
    class's teacher, so it takes a resolved ``enrollment`` rather than ids.
    """
    try:
        # Get or create Grade record
        grade, _ = Grade.objects.get_or_create(enrollment=enrollment)

        # Update midterm scores
        midterm_exam = enrollment.exam_results.filter(exam__exam_type='M').first()
        if midterm_exam:
            if request.POST.get('mid_reading'):
                midterm_exam.student_reading_score = float(request.POST.get('mid_reading')) * 5
            if request.POST.get('mid_writing'):
                midterm_exam.student_writing_score = float(request.POST.get('mid_writing')) * 5
            if request.POST.get('mid_listening'):
                midterm_exam.student_listening_score = float(request.POST.get('mid_listening')) * 5
            if request.POST.get('mid_test'):
                midterm_exam.student_mc_score = float(request.POST.get('mid_test')) * 5

            midterm_exam.total_score = (
                    midterm_exam.student_mc_score * 0.1 +
                    midterm_exam.student_reading_score * 0.3 +
                    midterm_exam.student_listening_score * 0.3 +
                    midterm_exam.student_writing_score * 0.3
            )
            midterm_exam.save()

        # Update final scores
        final_exam = enrollment.exam_results.filter(exam__exam_type='F').first()
        if final_exam:
            if request.POST.get('final_reading'):
                final_exam.student_reading_score = float(request.POST.get('final_reading')) * 5
            if request.POST.get('final_writing'):
                final_exam.student_writing_score = float(request.POST.get('final_writing')) * 5
            if request.POST.get('final_listening'):
                final_exam.student_listening_score = float(request.POST.get('final_listening')) * 5
            if request.POST.get('final_test'):
                final_exam.student_mc_score = float(request.POST.get('final_test')) * 5

            final_exam.total_score = (
                    final_exam.student_mc_score * 0.1 +
                    final_exam.student_reading_score * 0.3 +
                    final_exam.student_listening_score * 0.3 +
                    final_exam.student_writing_score * 0.3
            )
            final_exam.save()

        # Update Grade model fields
        if request.POST.get('class_activity'):
            grade.class_activity_grade = int(float(request.POST.get('class_activity')))

        if request.POST.get('teacher_extra'):
            grade.teacher_extra_grade = int(float(request.POST.get('teacher_extra')))

        # Grades may be entered as decimals; parse as float and round to the
        # integer grade fields (int("16.5") would otherwise raise ValueError).
        if request.POST.get('mid_reading') and request.POST.get('final_reading'):
            grade.reading_grade = round(0.6 * float(request.POST.get('final_reading')) + 0.4 * float(request.POST.get('mid_reading')))

        if request.POST.get('mid_listening') and request.POST.get('final_listening'):
            grade.listening_grade = round(0.6 * float(request.POST.get('final_listening')) + 0.4 * float(request.POST.get('mid_listening')))

        if request.POST.get('mid_test') and request.POST.get('final_test'):
            grade.mc_grade = round(0.6 * float(request.POST.get('final_test')) + 0.4 * float(request.POST.get('mid_test')))

        if request.POST.get('mid_writing') and request.POST.get('final_writing'):
            grade.writing_grade = round(0.6 * float(request.POST.get('final_writing')) + 0.4 * float(request.POST.get('mid_writing')))

        grade.save()

        messages.success(request, 'نمرات با موفقیت ذخیره شد')

        # Redirect to same page to prevent resubmission
        from django.shortcuts import redirect
        return redirect('institution:get_student_scores', student_id=enrollment.student_id, class_id=enrollment.classroom_id)

    except Exception as e:
        messages.error(request, f'خطا در ذخیره نمرات: {str(e)}')
        return redirect('institution:get_student_scores', student_id=enrollment.student_id, class_id=enrollment.classroom_id)


@login_required(login_url='accounts:login')
def exam_writing_answers(request, exam_id):
    """Teacher review screen for exam writing answers.

    Exams have no AI grading step, so student_writing_score stays 0 until the
    class's teacher scores each answer here; saving recomputes total_score.
    """
    user = request.user
    if user.user_type != 'T':
        raise PermissionDenied("Permission Denied")

    exam = get_object_or_404(Exam, id=exam_id)
    if exam.classroom.teacher != user.teacher_profile:
        raise PermissionDenied("Permission Denied")

    answers = list(
        ExamWritingStudentAnswer.objects
        .filter(exam_result__exam=exam)
        .select_related('exam_result__enrollment__student__user', 'writing_problem')
        .order_by('exam_result__enrollment__student__user__first_name')
    )

    if request.method == 'POST':
        saved = 0
        for answer in answers:
            raw = request.POST.get(f'score_{answer.id}')
            if raw in (None, ''):
                continue
            try:
                score = max(0.0, min(100.0, float(raw)))
            except ValueError:
                continue
            result = answer.exam_result
            result.student_writing_score = score
            result.finalize_exam()  # recompute total with the writing weight
            saved += 1
        messages.success(request, f'{saved} نمره نوشتاری ذخیره شد')
        return redirect('institution:exam_writing_answers', exam_id=exam_id)

    try:
        problem = exam.writing_problem
    except ExamWritingProblem.DoesNotExist:
        problem = None

    return render(request, 'exam_writing_review.html', {
        'exam': exam,
        'answers': answers,
        'problem': problem,
    })


@login_required(login_url='accounts:login')
def exam_answers(request, exam_id):
    """Teacher view of every student's full answer sheet for one exam
    (midterm or final): what they picked in each section and whether it was
    correct, plus their written response and section scores."""
    user = request.user
    if user.user_type != 'T':
        raise PermissionDenied("Permission Denied")

    exam = get_object_or_404(Exam, id=exam_id)
    if exam.classroom.teacher != user.teacher_profile:
        raise PermissionDenied("Permission Denied")

    results = (
        ExamResult.objects
        .filter(exam=exam)
        .select_related('enrollment__student__user')
        .prefetch_related(
            'mc_student_answers__problem', 'mc_student_answers__selected_answer',
            'reading_student_answers__reading_problem', 'reading_student_answers__selected_answer',
            'listening_student_answers__listening_problem', 'listening_student_answers__selected_answer',
        )
        .order_by('enrollment__student__user__first_name',
                  'enrollment__student__user__last_name')
    )

    sheets = []
    for result in results:
        student_user = result.enrollment.student.user
        try:
            writing = result.writing_student_answer
        except ExamWritingStudentAnswer.DoesNotExist:
            writing = None
        sheets.append({
            'name': student_user.get_full_name().strip() or student_user.username,
            'first_letter': (student_user.first_name or student_user.username)[:1],
            'mc': list(result.mc_student_answers.all()),
            'reading': list(result.reading_student_answers.all()),
            'listening': list(result.listening_student_answers.all()),
            'writing': writing,
            'mc_score': result.student_mc_score,
            'reading_score': result.student_reading_score,
            'writing_score': result.student_writing_score,
            'listening_score': result.student_listening_score,
            'total': result.total_score,
        })

    return render(request, 'exam_answers.html', {'exam': exam, 'sheets': sheets})


@login_required(login_url='accounts:login')
def student_exam_answers(request, exam_result_id):
    """A student reviewing their OWN finalized exam: what they answered, whether
    each was correct, and their per-section + total scores."""
    exam_result = _owned_exam_result(request, exam_result_id)
    try:
        writing = exam_result.writing_student_answer
    except ExamWritingStudentAnswer.DoesNotExist:
        writing = None
    sheet = {
        'mc': list(exam_result.mc_student_answers.select_related('problem', 'selected_answer')),
        'reading': list(exam_result.reading_student_answers.select_related('reading_problem', 'selected_answer')),
        'listening': list(exam_result.listening_student_answers.select_related('listening_problem', 'selected_answer')),
        'writing': writing,
        'mc_score': exam_result.student_mc_score,
        'reading_score': exam_result.student_reading_score,
        'writing_score': exam_result.student_writing_score,
        'listening_score': exam_result.student_listening_score,
        'total': exam_result.total_score,
    }
    return render(request, 'student_exam_answers.html', {
        'exam': exam_result.exam, 'sheet': sheet})


@login_required(login_url='accounts:login')
def certificate(request, enrollment_id):
    """Printable course certificate/transcript. Only the owning student, and
    only once a final grade exists."""
    user = request.user
    if user.user_type != 'S':
        raise PermissionDenied("Permission Denied")
    enrollment = get_object_or_404(
        Enrollment.objects.select_related('classroom__teacher__user', 'student__user'),
        id=enrollment_id, student=user.student_profile)

    final_grade = enrollment.final_grade
    if final_grade is None:
        messages.info(request, 'گواهی پس از ثبت نمره نهایی در دسترس قرار می‌گیرد.')
        return redirect('institution:student_dashboard')

    passed = final_grade >= 50
    grade = getattr(enrollment, 'grade', None)
    return render(request, 'certificate.html', {
        'enrollment': enrollment,
        'final_grade': final_grade,
        'passed': passed,
        'grade': grade,
    })


@login_required(login_url='accounts:login')
def take_attendance(request, class_id):
    user = request.user
    if user.user_type != 'T':
        raise PermissionDenied("Permission Denied")

    teacher = user.teacher_profile

    classroom = get_object_or_404(Class, id=class_id, teacher=teacher)

    enrollments = Enrollment.objects.filter(classroom=classroom)

    if request.method == "POST":
        today = date.today()
        for enrollment in enrollments:
            status = request.POST.get(f"attendance_{enrollment.id}")
            if status not in ('P', 'A'):
                continue
            # One record per enrollment per day (respects the
            # unique_attendance_per_day constraint); re-submitting updates the
            # existing mark instead of raising an IntegrityError.
            Attendance.objects.update_or_create(
                enrollment=enrollment,
                date=today,
                defaults={'status': status, 'marked_by': teacher},
            )

        return redirect("institution:class_dashboard", class_id=class_id)

    attendance_map = {
        a.enrollment_id: a.status
        for a in Attendance.objects.filter(enrollment__in=enrollments, date=date.today())
    }

    # Materialize and annotate each enrollment with today's status so the
    # template can prefill the radios without a custom dict-lookup filter.
    enrollments = list(enrollments)
    for enrollment in enrollments:
        enrollment.attendance_status = attendance_map.get(enrollment.id)

    return render(
        request,
        "take_attendance.html",
        {
            "classroom": classroom,
            "enrollments": enrollments,
            "attendance_map": attendance_map,
        }
    )


@login_required(login_url='accounts:login')
def partner_up(request):
    user = request.user
    if user.user_type != 'S':
        raise PermissionDenied("Permission Denied")

    student = user.student_profile

    if not student.current_level:
        return render(request, 'placement_test_first.html')

    # Student already in partner group?
    if PartnerGroup.objects.filter(
        Q(student1=student) | Q(student2=student)
    ).exists():
        return redirect("institution:partnership_dashboard")

    pending_request = RequestPartner.objects.filter(student=student, status='P').first()
    if pending_request:
        return render(request, 'partnership_pending.html', {'partner_request': pending_request})

    if request.method == "POST":
        form = RequestPartnerForm(request.POST)
        if not form.is_valid():
            return render(request, "partner_up.html", {"form": form})

        # Ensure student doesn't already have a pending request
        old_request = getattr(student, "partner_request", None)
        if old_request and old_request.status == "P":
            return render(request, "partnership_pending.html", {'partner_request': old_request})

        req = form.save(commit=False)
        req.student = student

        with transaction.atomic():

            # Find another request with overlapping schedule
            others = (
                RequestPartner.objects
                .select_for_update(skip_locked=True)
                .filter(
                    status="P",
                    student__current_level=student.current_level
                )
                .exclude(student=student)
            )

            # Match on ANY shared available day, not an identical day pattern.
            day_overlap_filter = Q()
            for _day in ('monday', 'tuesday', 'wednesday', 'thursday',
                         'friday', 'saturday', 'sunday'):
                if getattr(req, _day):
                    day_overlap_filter |= Q(**{_day: True})

            if day_overlap_filter:
                others = others.filter(day_overlap_filter)

            # Time overlap
            others = others.filter(
                start_time__lte=req.end_time,
                end_time__gte=req.start_time,
            )

            match = others.first()

            if match:
                # Create partner group
                meeting_id = uuid.uuid4().hex[:8]
                link = f"https://meet.jit.si/{student.current_level}-{meeting_id}"

                PartnerGroup.objects.create(
                    student1=student,
                    student2=match.student,
                    level=student.current_level,
                    meeting_link=link
                )

                match.status = "A"
                req.status = "A"
                match.save()
                req.save()

                # Notify both partners that they were matched (best-effort).
                msg = f'هم‌تمرین شما پیدا شد! لینک جلسه گفتگو:\n{link}'
                send_sms(student.user.username, msg)
                send_sms(match.student.user.username, msg)

                return redirect("institution:partnership_dashboard")

            # No match → save request as pending
            req.status = "P"
            req.save()
            return render(request, "partnership_pending.html", {'partner_request': req})

    # GET request
    form = RequestPartnerForm()
    return render(request, "partner_up.html", {"form": form})


@login_required(login_url='accounts:login')
@require_http_methods(["POST"])
def cancel_partnership(request):
    student = request.user.student_profile

    # Find the active group
    group = PartnerGroup.objects.filter(
        Q(student1=student) | Q(student2=student)
    ).first()

    if not group:
        return redirect("institution:partner_up")  # Nothing to cancel

    # Identify both students
    s1 = group.student1
    s2 = group.student2

    # Delete their partner requests safely
    req1 = getattr(s1, "partner_request", None)
    req2 = getattr(s2, "partner_request", None)

    if req1:
        req1.delete()
    if req2:
        req2.delete()

    # Delete the group
    group.delete()

    # Both students now have no partner and no active request
    return redirect("institution:partner_up")


@login_required(login_url='accounts:login')
def partnership_dashboard(request):
    student = request.user.student_profile
    partner_group = PartnerGroup.objects.filter(
        Q(student1__id=student.id) | Q(student2__id=student.id)
    ).first()

    other_student = None
    if partner_group:
        other_student = (
            partner_group.student2
            if partner_group.student1 == student
            else partner_group.student1
        )

    return render(request, 'partnership_dashboard.html', {
        'partner_group': partner_group,
        'student': student,
        'partner': other_student
    })


@login_required(login_url='accounts:login')
def student_classes_list(request):
    """Display all available classes for students"""
    user = request.user

    if user.user_type != 'S':
        raise PermissionDenied('Permission Denied')

    student = user.student_profile

    # Get all active classes
    classes = Class.objects.filter(is_active=True).select_related('teacher__user')

    # Get student's enrolled classes
    enrolled_class_ids = set(
        Enrollment.objects.filter(student=student)
        .values_list('classroom_id', flat=True)
    )

    # Format classes data for template
    classes_data = []
    for classroom in classes:
        # Get teacher name
        teacher_name = f"{classroom.teacher.user.first_name} {classroom.teacher.user.last_name}".strip()
        if not teacher_name:
            teacher_name = classroom.teacher.user.username

        # Format days
        DAYS_MAP = {
            'saturday': 'شنبه',
            'sunday': 'یکشنبه',
            'monday': 'دوشنبه',
            'tuesday': 'سه‌شنبه',
            'wednesday': 'چهارشنبه',
            'thursday': 'پنج‌شنبه',
            'friday': 'جمعه',
        }

        day_names = [DAYS_MAP.get(day, day) for day in classroom.days]

        # Format time (2-hour duration)
        start_time = classroom.time.strftime('%H:%M')
        end_hour = (classroom.time.hour + 2) % 24
        end_minute = classroom.time.minute
        end_time = f"{end_hour:02d}:{end_minute:02d}"

        # Calculate remaining capacity
        enrolled_count = classroom.enrollments.count()
        remaining_capacity = classroom.capacity - enrolled_count

        classes_data.append({
            'id': classroom.id,
            'name': classroom.name,
            'level': classroom.level,
            'teacher': teacher_name,
            'time': f"{start_time} تا {end_time}",
            'days': day_names,
            'remaining_capacity': remaining_capacity,
            'is_full': remaining_capacity <= 0,
            'is_enrolled': classroom.id in enrolled_class_ids,
            'price': classroom.price,
        })

    context = {
        'classes': classes_data,
    }

    return render(request, 'classes_list.html', context)


def _enrollment_blocker(student, classroom):
    """Return a Persian message if this student may NOT enroll in this class,
    else None. Shared by the free path, the paid path, and the payment callback
    so the rules can't drift between them."""
    if classroom.enrollments.count() >= classroom.capacity:
        return 'ظرفیت این کلاس به اتمام رسیده است.'
    if Enrollment.objects.filter(student=student, classroom__is_active=True).exists():
        return 'کلاس کنونی شما هنوز به اتمام نرسیده است.'
    if Enrollment.objects.filter(student=student, classroom=classroom).exists():
        return 'شما قبلا در این کلاس ثبت نام کرده‌اید.'
    return None


@login_required(login_url='accounts:login')
def enroll_to_class(request, class_id):
    """Free classes enroll immediately; paid classes go through the gateway."""
    if request.method != 'POST':
        return redirect('institution:student_classes_list')

    user = request.user
    if user.user_type != 'S':
        raise PermissionDenied('Permission Denied')

    student = user.student_profile

    with transaction.atomic():
        classroom = get_object_or_404(Class.objects.select_for_update(), id=class_id)
        blocker = _enrollment_blocker(student, classroom)
        if blocker:
            messages.warning(request, blocker)
            return redirect('institution:student_classes_list')

        # Paid class -> start a payment and hand off to the gateway.
        if classroom.price and classroom.price > 0:
            payment = Payment.objects.create(
                student=student, classroom=classroom, amount=classroom.price)
        else:
            # Free class -> enroll right here under the same row lock.
            Enrollment.objects.create(student=student, classroom=classroom)
            messages.success(request, f'ثبت‌نام در کلاس {classroom.name} با موفقیت انجام شد.')
            return redirect('institution:student_classes_list')

    # Outside the lock (gateway calls are slow): send the student to pay.
    callback_url = request.build_absolute_uri(reverse('institution:payment_callback'))
    try:
        pay_url = get_gateway().start(payment, callback_url)
    except Exception:
        logger.exception("Payment start failed for payment %s", payment.id)
        payment.status = 'F'
        payment.save(update_fields=['status'])
        messages.error(request, 'شروع پرداخت با خطا مواجه شد. لطفا دوباره تلاش کنید.')
        return redirect('institution:student_classes_list')
    return redirect(pay_url)


@login_required(login_url='accounts:login')
def payment_callback(request):
    """Gateway returns the user here. Verify, then create the enrollment."""
    user = request.user
    if user.user_type != 'S':
        raise PermissionDenied('Permission Denied')

    authority = request.GET.get('Authority', '')
    payment = get_object_or_404(
        Payment, authority=authority, student=user.student_profile)

    if payment.status == 'S':
        messages.info(request, 'این پرداخت قبلا ثبت شده است.')
        return redirect('institution:student_dashboard')

    if not get_gateway().verify(payment, request):
        payment.status = 'F'
        payment.save(update_fields=['status'])
        messages.error(request, 'پرداخت ناموفق بود یا لغو شد.')
        return redirect('institution:student_classes_list')

    # Payment confirmed — take the seat now, under the same row lock, re-checking
    # eligibility (capacity may have filled during the gateway round-trip).
    with transaction.atomic():
        classroom = Class.objects.select_for_update().filter(id=payment.classroom_id).first()
        blocker = _enrollment_blocker(user.student_profile, classroom) if classroom else 'کلاس یافت نشد.'
        if blocker:
            # Paid but can't seat them: mark success (money took) and tell them to
            # contact support for a refund/placement rather than silently losing it.
            payment.status = 'S'
            payment.ref_id = payment.ref_id or 'PAID-NO-SEAT'
            payment.paid_at = timezone.now()
            payment.save(update_fields=['status', 'ref_id', 'paid_at'])
            messages.error(request, f'پرداخت انجام شد اما ثبت‌نام ممکن نشد: {blocker} با پشتیبانی تماس بگیرید.')
            return redirect('institution:student_classes_list')

        Enrollment.objects.create(student=user.student_profile, classroom=classroom)
        payment.status = 'S'
        payment.paid_at = timezone.now()
        payment.save(update_fields=['status', 'paid_at'])

    messages.success(request, f'پرداخت موفق بود و در کلاس {classroom.name} ثبت‌نام شدید.')
    return redirect('institution:student_dashboard')


@login_required(login_url='accounts:login')
def student_profile(request):
    user = request.user
    student = user.student_profile
    if request.method == 'GET':
        return render(request, 'student_profile.html', {'student': student})

    elif request.method == 'POST':
        name=request.POST.get('name')
        last_name=request.POST.get('last_name')
        phone=request.POST.get('phone')
        email=request.POST.get('email')
        # The phone becomes the login username, so it must be a valid 09xxxxxxxxx.
        if not phone or not re.fullmatch(r'09\d{9}', phone):
            messages.error(request, 'شماره موبایل نامعتبر است.')
            return redirect('institution:student_profile')
        existing_user = User.objects.filter(username=phone).exclude(id=user.id).exists()
        if existing_user:
            messages.error(request, 'این شماره قبلا ثبت نام شده است.')
            return redirect('institution:student_profile')
        else:
            flag = False
            user.first_name = name
            user.last_name = last_name
            user.email = email
            if user.username != phone:
                user.username = phone
                flag=True
            messages.success(request, 'اطلاعات شما با موفقیت تغییر یافت.')
            user.save()
            if flag:
                return redirect('accounts:logout')
            return render(request, 'student_profile.html', {'student': student})


@login_required(login_url='accounts:login')
def teacher_profile(request):
    user = request.user
    teacher = user.teacher_profile
    if request.method == 'GET':
        return render(request, 'teacher_profile.html', {'teacher': teacher})

    elif request.method == 'POST':
        phone=request.POST.get('phone')
        email=request.POST.get('email')
        card_number=request.POST.get('card_number')

        # The phone becomes the login username, so it must be a valid 09xxxxxxxxx.
        if not phone or not re.fullmatch(r'09\d{9}', phone):
            messages.error(request, 'شماره موبایل نامعتبر است.')
            return redirect('institution:teacher_profile')
        existing_user = User.objects.filter(username=phone).exclude(id=user.id).exists()
        if existing_user:
            messages.error(request, 'این شماره قبلا ثبت نام شده است.')
            return redirect('institution:teacher_profile')
        else:
            flag = False
            user.email = email
            teacher.card_number = card_number
            if user.username != phone:
                user.username = phone
                flag=True
            messages.success(request, 'اطلاعات شما با موفقیت تغییر یافت.')
            user.save()
            teacher.save()
            if flag:
                return redirect('accounts:logout')
            return render(request, 'teacher_profile.html', {'teacher': teacher})


@login_required(login_url='accounts:login')
def start_test(request):
    # Duration shown on the consent gate; the actual test picks a random
    # active PlacementTest, all of which share this default duration.
    placement_test = PlacementTest.objects.filter(is_active=True).first()
    return render(request, 'start_test.html', {'placement_test': placement_test})


@login_required(login_url='accounts:login')
def display_level(request):
    if request.method != 'GET':
        return HttpResponse('Invalid request.')

    user = request.user
    if user.user_type != 'S':
        raise PermissionDenied('Permission Denied.')

    student=user.student_profile
    test_result=TestResult.objects.filter(student__id=student.id).first()
    if not test_result:
        raise Http404("نتیجه آزمونی برای این کاربر یافت نشد.")

    if not student.current_level:
        final_level = test_result.calculate_level(test_result.calculate_weighted_score())
        student.current_level = final_level
        student.save()
        # Persist the overall level on the result too (it was never written,
        # so admin/reports that read calculated_level always showed blank).
        test_result.calculated_level = final_level
        test_result.save(update_fields=['calculated_level'])
    return render(request, 'display_level.html', {'student': student, 'test_result': test_result})


@login_required(login_url='accounts:login')
def teacher_calendar(request):
    user = request.user
    teacher = user.teacher_profile

    # Day names mapping
    DAYS_MAP = {
        'saturday': 'شنبه',
        'sunday': 'یکشنبه',
        'monday': 'دوشنبه',
        'tuesday': 'سه‌شنبه',
        'wednesday': 'چهارشنبه',
        'thursday': 'پنج‌شنبه',
        'friday': 'جمعه',
    }

    # Weekday order for sorting (Saturday=0)
    WEEKDAY_ORDER = {
        'saturday': 0,
        'sunday': 1,
        'monday': 2,
        'tuesday': 3,
        'wednesday': 4,
        'thursday': 5,
        'friday': 6,
    }

    # Show the teacher's active classes' weekly sessions — same set the
    # "کلاس‌ها" page shows. (The previous start_date/end_date window silently
    # hid active classes whose stored dates didn't cover the current week,
    # so the calendar looked empty while "کلاس‌ها" listed the same classes.)
    active_classes = Class.objects.filter(teacher=teacher, is_active=True)

    # Build schedule list
    schedule = []

    for class_obj in active_classes:
        for day in class_obj.days:
            schedule.append({
                'day_name': DAYS_MAP.get(day, day),
                'day_order': WEEKDAY_ORDER.get(day, 7),
                'time': class_obj.time.strftime('%H:%M'),
                'class_name': class_obj.name,
                'level': class_obj.level,
                'badge': 'آنلاین'
            })

    # Sort by day order
    schedule.sort(key=lambda x: x['day_order'])

    context = {
        'user': user,
        'schedule': schedule,
        # Saturday-first column order for the week board (template can't build lists)
        'week_days': [DAYS_MAP[d] for d in ('saturday', 'sunday', 'monday', 'tuesday',
                                            'wednesday', 'thursday', 'friday')],
    }

    return render(request, 'teacher_calendar.html', context)



@login_required(login_url='accounts:login')
def teacher_classes(request):
    user = request.user
    teacher = user.teacher_profile

    # Get today's info
    today = datetime.now().date()
    today_weekday = today.weekday()

    # Weekday mapping (Monday=0 in Python's weekday())
    PYTHON_TO_PERSIAN = {
        5: 'saturday',  # Saturday
        6: 'sunday',  # Sunday
        0: 'monday',  # Monday
        1: 'tuesday',  # Tuesday
        2: 'wednesday',  # Wednesday
        3: 'thursday',  # Thursday
        4: 'friday',  # Friday
    }

    PERSIAN_TO_PYTHON = {v: k for k, v in PYTHON_TO_PERSIAN.items()}

    DAYS_MAP = {
        'saturday': 'شنبه',
        'sunday': 'یکشنبه',
        'monday': 'دوشنبه',
        'tuesday': 'سه‌شنبه',
        'wednesday': 'چهارشنبه',
        'thursday': 'پنج‌شنبه',
        'friday': 'جمعه',
    }

    today_persian = PYTHON_TO_PERSIAN.get(today_weekday)

    # Get active classes
    active_classes = Class.objects.filter(
        teacher=teacher,
        is_active=True
    ).annotate(
        student_count=Count('enrollments')
    )

    # Calculate stats

    # 1. Today's sessions
    sessions_today = sum(1 for c in active_classes if today_persian in c.days)

    # 2. Weekly teaching hours (2 hours per class per day)
    total_weekly_hours = sum(len(c.days) * 2 for c in active_classes)

    # 3. Total students (unique across all classes)
    total_students = Enrollment.objects.filter(
        classroom__teacher=teacher,
        classroom__is_active=True
    ).values('student').distinct().count()

    # 4. Total active courses
    total_active = active_classes.count()

    # Build course cards data
    courses = []

    for class_obj in active_classes:
        # Format days display
        day_names = [DAYS_MAP.get(day, day) for day in class_obj.days]
        if len(day_names) > 1:
            days_display = ' و '.join(day_names)
        else:
            days_display = day_names[0] if day_names else ''

        time_display = f"{days_display} - ساعت {class_obj.time.strftime('%H:%M')}"

        # Calculate next session
        next_session_text = calculate_next_session(class_obj.days, today, PERSIAN_TO_PYTHON)

        courses.append({
            'id': class_obj.id,
            'name': class_obj.name,
            'level': class_obj.level,
            'student_count': class_obj.student_count,
            'time_display': time_display,
            'next_session': next_session_text,
            'meeting_link': class_obj.meeting_link,
        })

    context = {
        'sessions_today': sessions_today,
        'weekly_hours': total_weekly_hours,
        'total_students': total_students,
        'total_active': total_active,
        'courses': courses,
        'courses_count': len(courses),
    }

    return render(request, 'teacher_classes.html', context)


def calculate_next_session(days, today, persian_to_python):
    """Calculate when the next session is"""
    if not days:
        return "نامشخص"

    today_weekday = today.weekday()

    # Convert class days to Python weekdays
    class_weekdays = [persian_to_python.get(day) for day in days if persian_to_python.get(day) is not None]
    class_weekdays.sort()

    # Find next occurrence
    min_days_ahead = None

    for class_day in class_weekdays:
        if class_day > today_weekday:
            # This week
            days_ahead = class_day - today_weekday
        elif class_day == today_weekday:
            # Today
            days_ahead = 0
        else:
            # Next week
            days_ahead = (7 - today_weekday) + class_day

        if min_days_ahead is None or days_ahead < min_days_ahead:
            min_days_ahead = days_ahead

    # If no future session this week, check next week
    if min_days_ahead is None or min_days_ahead > 7:
        min_days_ahead = (7 - today_weekday) + min(class_weekdays)

    # Format output
    if min_days_ahead == 0:
        return "امروز"
    elif min_days_ahead == 1:
        return "فردا"
    elif min_days_ahead == 2:
        return "پس‌فردا"
    else:
        return f"{min_days_ahead} روز دیگر"

@login_required(login_url='accounts:login')
def class_dashboard(request, class_id):
    user = request.user
    teacher = user.teacher_profile

    # Get the class and verify it belongs to this teacher
    classroom = get_object_or_404(Class, id=class_id, teacher=teacher)

    # Day names mapping
    DAYS_MAP = {
        'saturday': 'شنبه',
        'sunday': 'یکشنبه',
        'monday': 'دوشنبه',
        'tuesday': 'سه‌شنبه',
        'wednesday': 'چهارشنبه',
        'thursday': 'پنج‌شنبه',
        'friday': 'جمعه',
    }

    # Format days display
    day_names = [DAYS_MAP.get(day, day) for day in classroom.days]
    if len(day_names) > 1:
        days_display = ' و '.join(day_names)
    else:
        days_display = day_names[0] if day_names else ''

    # Get enrolled students with their grades
    enrollments = Enrollment.objects.filter(
        classroom=classroom
    ).select_related('student__user').order_by('student__user__first_name', 'student__user__last_name')

    students_data = []
    for enrollment in enrollments:
        student = enrollment.student

        # Get student's full name (first name + last name, or username as fallback)
        full_name = f"{student.user.first_name} {student.user.last_name}".strip()
        if not full_name:
            full_name = student.user.username

        # Get first letter for avatar
        first_letter = full_name[0] if full_name else 'S'

        # Get final grade
        final_grade = enrollment.final_grade

        students_data.append({
            'id': student.id,
            'name': full_name,
            'first_letter': first_letter,
            'final_grade': final_grade,
        })

    # Handle news creation
    if request.method == 'POST' and 'create_news' in request.POST:
        content = request.POST.get('news_content', '').strip()
        if content:
            News.objects.create(
                classroom=classroom,
                content=content,
                written_date=date.today()
            )
            messages.success(request, 'اطلاعیه با موفقیت منتشر شد')
            return redirect('institution:class_dashboard', class_id=class_id)
        else:
            messages.error(request, 'متن اطلاعیه نمی‌تواند خالی باشد')

    # Get news/announcements (newest first)
    news_list = News.objects.filter(classroom=classroom).order_by('-written_date')
    # Annotate each exam so the template can lock editing once results exist
    # (Exam has no has_results attribute of its own).
    exams = list(Exam.objects.filter(classroom=classroom))
    for exam_obj in exams:
        exam_obj.has_results = ExamResult.objects.filter(exam=exam_obj).exists()

    context = {
        'classroom': classroom,
        'days_display': days_display,
        'time_display': classroom.time.strftime('%H:%M'),
        'students': students_data,
        'news_list': news_list,
        'enrollments': enrollments,
        'exams':exams
    }

    return render(request, 'class_dashboard.html', context)


# teacher_settings + teacher_update_profile were merged into teacher_profile:
# both pages carried the same fields, and teacher_profile already handles the
# profile POST (with phone-uniqueness check + logout-on-phone-change).


@login_required(login_url='accounts:login')
def teacher_change_password(request):
    if request.method == 'POST':
        user = request.user

        current_password = request.POST.get('curr_pass', '')
        new_password = request.POST.get('new_pass', '')
        new_password_repeat = request.POST.get('new_pass_repeat', '')

        # Validate current password
        if not user.check_password(current_password):
            messages.error(request, 'رمز عبور فعلی اشتباه است')
            return redirect('institution:teacher_profile')

        # Validate new passwords match
        if new_password != new_password_repeat:
            messages.error(request, 'رمز عبور جدید و تکرار آن یکسان نیستند')
            return redirect('institution:teacher_profile')

        # Validate password length
        if len(new_password) < 8:
            messages.error(request, 'رمز عبور باید حداقل ۸ کاراکتر باشد')
            return redirect('institution:teacher_profile')

        # Update password
        user.set_password(new_password)
        user.save()

        # Keep user logged in after password change
        update_session_auth_hash(request, user)

        messages.success(request, 'رمز عبور با موفقیت تغییر یافت')
        return redirect('institution:teacher_profile')

    return redirect('institution:teacher_profile')


@login_required(login_url='accounts:login')
def create_exam(request, classroom_id):
    """View for creating a new exam with multiple question types"""
    classroom = get_object_or_404(Class, id=classroom_id)

    # Check if user is authorized (teacher of this class)
    if classroom.teacher != request.user.teacher_profile:
        messages.error(request, "شما مجاز به ایجاد آزمون برای این کلاس نیستید.")
        return redirect('institution:teacher_classes')

    if request.method == 'POST':
        try:
            with transaction.atomic():
                # Extract basic exam data
                exam_type = request.POST.get('exam_type')
                scheduled_date_str = request.POST.get('scheduled_date')
                questions_data = request.POST.get('questions_data')

                # Validate required fields
                if not exam_type or not scheduled_date_str:
                    messages.error(request, "لطفاً نوع آزمون و تاریخ برگزاری را مشخص کنید.")
                    return render(request, 'create_exam.html', {'classroom': classroom})

                if not questions_data:
                    messages.error(request, "لطفاً حداقل یک سوال به آزمون اضافه کنید.")
                    return render(request, 'create_exam.html', {'classroom': classroom})

                # Parse scheduled date (make it timezone-aware so deadline math is correct)
                scheduled_date = timezone.datetime.fromisoformat(scheduled_date_str)
                if timezone.is_naive(scheduled_date):
                    scheduled_date = timezone.make_aware(scheduled_date)

                # Parse questions data
                questions = json.loads(questions_data)

                if len(questions) == 0:
                    messages.error(request, "لطفاً حداقل یک سوال به آزمون اضافه کنید.")
                    return render(request, 'create_exam.html', {'classroom': classroom})

                # One exam per type per class (matches the DB unique constraint) —
                # fail with a clear message instead of a raw IntegrityError.
                if Exam.objects.filter(classroom=classroom, exam_type=exam_type).exists():
                    messages.error(request, "برای این کلاس قبلاً آزمونی از این نوع ایجاد شده است.")
                    return render(request, 'create_exam.html', {'classroom': classroom})

                exam_type_display = 'Midterm' if exam_type == 'M' else 'Final'
                exam_name = f"{exam_type_display}-{classroom.level}"

                # Create exam
                exam = Exam.objects.create(
                    classroom=classroom,
                    name=exam_name,
                    exam_type=exam_type,
                    scheduled_date=scheduled_date,
                    duration_minutes=90,
                    is_active=True
                )

                # Process each question based on type
                for idx, q_data in enumerate(questions):
                    q_type = q_data.get('type')

                    if q_type == 'mcq':
                        create_mcq_question(exam, q_data, idx)

                    elif q_type == 'writing':
                        create_writing_question(exam, q_data)

                    elif q_type == 'reading':
                        create_reading_question(exam, q_data)

                    elif q_type == 'listening':
                        create_listening_question(exam, q_data, request.FILES)

                messages.success(request, f"آزمون '{exam_name}' با موفقیت ایجاد شد.")
                return redirect('institution:class_dashboard', class_id=classroom_id)

        except json.JSONDecodeError:
            messages.error(request, "خطا در پردازش اطلاعات سوالات.")
        except Exception as e:
            messages.error(request, f"خطا در ایجاد آزمون: {str(e)}")

    return render(request, 'create_exam.html', {'classroom': classroom})


def create_mcq_question(exam, q_data, order):
    """Create a multiple choice question"""
    problem_text = q_data.get('question_text', '')
    options = q_data.get('options', [])
    correct_index = q_data.get('correct_answer', 0)

    if not problem_text or len(options) < 4:
        return

    problem = ExamMCProblem.objects.create(
        exam=exam,
        problem=problem_text,
        order=order
    )

    for opt_idx, opt_text in enumerate(options):
        ExamMCAnswer.objects.create(
            problem=problem,
            answer=opt_text,
            is_correct=(opt_idx == correct_index),
            order=opt_idx
        )


def create_writing_question(exam, q_data):
    """Create a writing question"""
    prompt_text = q_data.get('prompt', '')

    if not prompt_text:
        return

    ExamWritingProblem.objects.create(
        exam=exam,
        problem=prompt_text
    )


def create_reading_question(exam, q_data):
    """Create a reading passage with multiple questions"""
    passage_text = q_data.get('passage', '')
    sub_questions = q_data.get('sub_questions', [])

    if not passage_text or len(sub_questions) == 0:
        return

    # Create passage
    passage = ExamReadingPassage.objects.create(
        exam=exam,
        passage=passage_text
    )

    # Create sub-questions
    for idx, sub_q in enumerate(sub_questions):
        problem_text = sub_q.get('question_text', '')
        options = sub_q.get('options', [])
        correct_index = sub_q.get('correct_answer', 0)

        if not problem_text or len(options) < 4:
            continue

        reading_problem = ExamReadingProblem.objects.create(
            passage=passage,
            problem=problem_text,
            order=idx
        )

        for opt_idx, opt_text in enumerate(options):
            ExamReadingAnswer.objects.create(
                reading_problem=reading_problem,
                answer=opt_text,
                is_correct=(opt_idx == correct_index),
                order=opt_idx
            )


def create_listening_question(exam, q_data, files):
    """Create a listening passage with audio and multiple questions"""
    audio_file_key = q_data.get('audio_file_key')
    sub_questions = q_data.get('sub_questions', [])

    if not audio_file_key or audio_file_key not in files or len(sub_questions) == 0:
        return

    audio_file = files[audio_file_key]

    # Create listening passage
    passage = ExamListeningPassage.objects.create(
        exam=exam,
        audio_file=audio_file,
        title=f"Listening for {exam.name}"
    )

    # Create sub-questions
    for idx, sub_q in enumerate(sub_questions):
        problem_text = sub_q.get('question_text', '')
        options = sub_q.get('options', [])
        correct_index = sub_q.get('correct_answer', 0)

        if not problem_text or len(options) < 4:
            continue

        listening_problem = ExamListeningProblem.objects.create(
            listening_passage=passage,
            problem=problem_text,
            order=idx
        )

        for opt_idx, opt_text in enumerate(options):
            ExamListeningAnswer.objects.create(
                listening_problem=listening_problem,
                answer=opt_text,
                is_correct=(opt_idx == correct_index),
                order=opt_idx
            )

@login_required(login_url='accounts:login')
def edit_exam(request, exam_id):
    """View for editing an existing exam"""
    exam = get_object_or_404(Exam, id=exam_id)

    # Check if user is authorized (teacher of this class)
    if exam.classroom.teacher != request.user.teacher_profile:
        messages.error(request, "شما مجاز به ویرایش این آزمون نیستید.")
        return redirect('institution:teacher_classes')

    # Check if any student has started the exam
    has_results = ExamResult.objects.filter(exam=exam).exists()

    if request.method == 'POST':
        # Prevent editing if results exist
        if has_results:
            messages.error(request, "امکان ویرایش وجود ندارد. دانش‌آموزان این آزمون را شروع کرده‌اند.")
            return redirect('institution:edit_exam', exam_id=exam_id)

        try:
            with transaction.atomic():
                # Extract basic exam data
                exam_type = request.POST.get('exam_type')
                scheduled_date_str = request.POST.get('scheduled_date')
                questions_data = request.POST.get('questions_data')

                # Validate required fields
                if not exam_type or not scheduled_date_str:
                    messages.error(request, "لطفاً نوع آزمون و تاریخ برگزاری را مشخص کنید.")
                    return render(request, 'edit_exam.html', {
                        'exam': exam,
                        'has_results': has_results,
                        'existing_questions_json': serialize_exam_questions(exam)
                    })

                if not questions_data:
                    messages.error(request, "لطفاً حداقل یک سوال به آزمون اضافه کنید.")
                    return render(request, 'edit_exam.html', {
                        'exam': exam,
                        'has_results': has_results,
                        'existing_questions_json': serialize_exam_questions(exam)
                    })

                # Parse scheduled date (make it timezone-aware so deadline math is correct)
                scheduled_date = timezone.datetime.fromisoformat(scheduled_date_str)
                if timezone.is_naive(scheduled_date):
                    scheduled_date = timezone.make_aware(scheduled_date)

                # Parse questions data
                questions = json.loads(questions_data)

                if len(questions) == 0:
                    messages.error(request, "لطفاً حداقل یک سوال به آزمون اضافه کنید.")
                    return render(request, 'edit_exam.html', {
                        'exam': exam,
                        'has_results': has_results,
                        'existing_questions_json': serialize_exam_questions(exam)
                    })

                # Update basic exam info
                exam.exam_type = exam_type
                exam.scheduled_date = scheduled_date
                exam.save()

                # Track existing IDs to know what to delete
                existing_mcq_ids = set(ExamMCProblem.objects.filter(exam=exam).values_list('id', flat=True))
                existing_writing_ids = set(ExamWritingProblem.objects.filter(exam=exam).values_list('id', flat=True))
                existing_reading_passage_ids = set(ExamReadingPassage.objects.filter(exam=exam).values_list('id', flat=True))
                existing_listening_passage_ids = set(ExamListeningPassage.objects.filter(exam=exam).values_list('id', flat=True))

                processed_mcq_ids = set()
                processed_writing_ids = set()
                processed_reading_ids = set()
                processed_listening_ids = set()

                # Process each question based on type
                for idx, q_data in enumerate(questions):
                    q_type = q_data.get('type')
                    q_id = q_data.get('id')

                    if q_type == 'mcq':
                        updated_id = update_or_create_mcq_question(exam, q_data, idx, q_id)
                        if updated_id:
                            processed_mcq_ids.add(updated_id)

                    elif q_type == 'writing':
                        updated_id = update_or_create_writing_question(exam, q_data, q_id)
                        if updated_id:
                            processed_writing_ids.add(updated_id)

                    elif q_type == 'reading':
                        updated_id = update_or_create_reading_question(exam, q_data, q_id)
                        if updated_id:
                            processed_reading_ids.add(updated_id)

                    elif q_type == 'listening':
                        updated_id = update_or_create_listening_question(exam, q_data, request.FILES, q_id)
                        if updated_id:
                            processed_listening_ids.add(updated_id)

                # Delete questions that were removed
                delete_ids = existing_mcq_ids - processed_mcq_ids
                if delete_ids:
                    ExamMCProblem.objects.filter(id__in=delete_ids).delete()

                delete_ids = existing_writing_ids - processed_writing_ids
                if delete_ids:
                    ExamWritingProblem.objects.filter(id__in=delete_ids).delete()

                delete_ids = existing_reading_passage_ids - processed_reading_ids
                if delete_ids:
                    ExamReadingPassage.objects.filter(id__in=delete_ids).delete()

                delete_ids = existing_listening_passage_ids - processed_listening_ids
                if delete_ids:
                    ExamListeningPassage.objects.filter(id__in=delete_ids).delete()

                messages.success(request, f"آزمون '{exam.name}' با موفقیت به‌روزرسانی شد.")
                return redirect('institution:class_dashboard', class_id=exam.classroom.id)

        except json.JSONDecodeError:
            messages.error(request, "خطا در پردازش اطلاعات سوالات.")
        except Exception as e:
            messages.error(request, f"خطا در به‌روزرسانی آزمون: {str(e)}")

    # GET request - show edit form
    existing_questions_json = serialize_exam_questions(exam)

    return render(request, 'edit_exam.html', {
        'exam': exam,
        'classroom': exam.classroom,
        'has_results': has_results,
        'existing_questions_json': existing_questions_json
    })


def serialize_exam_questions(exam):
    """Serialize all questions from an exam into JSON format for the frontend"""
    questions = []

    # MCQ Questions
    mcq_problems = ExamMCProblem.objects.filter(exam=exam).order_by('order')
    for mcq in mcq_problems:
        answers = mcq.answers.order_by('order')
        options = [ans.answer for ans in answers]
        correct_answer = next((i for i, ans in enumerate(answers) if ans.is_correct), 0)

        questions.append({
            'type': 'mcq',
            'id': mcq.id,
            'question_text': mcq.problem,
            'options': options,
            'correct_answer': correct_answer
        })

    # Writing Questions
    writing_problems = ExamWritingProblem.objects.filter(exam=exam)
    for writing in writing_problems:
        questions.append({
            'type': 'writing',
            'id': writing.id,
            'prompt': writing.problem
        })

    # Reading Passages
    reading_passages = ExamReadingPassage.objects.filter(exam=exam)
    for passage in reading_passages:
        sub_questions = []
        reading_problems = passage.reading_problems.order_by('order')

        for reading_prob in reading_problems:
            answers = reading_prob.answers.order_by('order')
            options = [ans.answer for ans in answers]
            correct_answer = next((i for i, ans in enumerate(answers) if ans.is_correct), 0)

            sub_questions.append({
                'id': reading_prob.id,
                'question_text': reading_prob.problem,
                'options': options,
                'correct_answer': correct_answer
            })

        questions.append({
            'type': 'reading',
            'passage_id': passage.id,
            'passage': passage.passage,
            'sub_questions': sub_questions
        })

    # Listening Passages
    listening_passages = ExamListeningPassage.objects.filter(exam=exam)
    for passage in listening_passages:
        sub_questions = []
        listening_problems = passage.listening_problems.order_by('order')

        for listening_prob in listening_problems:
            answers = listening_prob.answers.order_by('order')
            options = [ans.answer for ans in answers]
            correct_answer = next((i for i, ans in enumerate(answers) if ans.is_correct), 0)

            sub_questions.append({
                'id': listening_prob.id,
                'question_text': listening_prob.problem,
                'options': options,
                'correct_answer': correct_answer
            })

        questions.append({
            'type': 'listening',
            'passage_id': passage.id,
            'audio_url': passage.audio_file.url if passage.audio_file else None,
            'audio_filename': passage.audio_file.name.split('/')[-1] if passage.audio_file else None,
            'sub_questions': sub_questions
        })

    return json.dumps(questions, ensure_ascii=False)


def update_or_create_mcq_question(exam, q_data, order, existing_id=None):
    """Update existing MCQ question or create new one"""
    problem_text = q_data.get('question_text', '')
    options = q_data.get('options', [])
    correct_index = q_data.get('correct_answer', 0)

    if not problem_text or len(options) < 4:
        return None

    if existing_id:
        # Update existing
        try:
            problem = ExamMCProblem.objects.get(id=existing_id, exam=exam)
            problem.problem = problem_text
            problem.order = order
            problem.save()

            # Update answers
            answers = problem.answers.order_by('order')
            for idx, (answer, opt_text) in enumerate(zip(answers, options)):
                answer.answer = opt_text
                answer.is_correct = (idx == correct_index)
                answer.save()

            return problem.id
        except ExamMCProblem.DoesNotExist:
            existing_id = None

    if not existing_id:
        # Create new
        problem = ExamMCProblem.objects.create(
            exam=exam,
            problem=problem_text,
            order=order
        )

        for opt_idx, opt_text in enumerate(options):
            ExamMCAnswer.objects.create(
                problem=problem,
                answer=opt_text,
                is_correct=(opt_idx == correct_index),
                order=opt_idx
            )

        return problem.id


def update_or_create_writing_question(exam, q_data, existing_id=None):
    """Update existing writing question or create new one"""
    prompt_text = q_data.get('prompt', '')

    if not prompt_text:
        return None

    if existing_id:
        # Update existing
        try:
            writing = ExamWritingProblem.objects.get(id=existing_id, exam=exam)
            writing.problem = prompt_text
            writing.save()
            return writing.id
        except ExamWritingProblem.DoesNotExist:
            existing_id = None

    if not existing_id:
        # Create new
        writing = ExamWritingProblem.objects.create(
            exam=exam,
            problem=prompt_text
        )
        return writing.id


def update_or_create_reading_question(exam, q_data, existing_passage_id=None):
    """Update existing reading passage or create new one"""
    passage_text = q_data.get('passage', '')
    sub_questions = q_data.get('sub_questions', [])

    if not passage_text or len(sub_questions) == 0:
        return None

    if existing_passage_id:
        # Update existing passage
        try:
            passage = ExamReadingPassage.objects.get(id=existing_passage_id, exam=exam)
            passage.passage = passage_text
            passage.save()

            # Track existing sub-question IDs
            existing_sub_ids = set(passage.reading_problems.values_list('id', flat=True))
            processed_sub_ids = set()

            # Update or create sub-questions
            for idx, sub_q in enumerate(sub_questions):
                sub_id = sub_q.get('id')
                problem_text = sub_q.get('question_text', '')
                options = sub_q.get('options', [])
                correct_index = sub_q.get('correct_answer', 0)

                if not problem_text or len(options) < 4:
                    continue

                if sub_id:
                    # Update existing sub-question
                    try:
                        reading_problem = ExamReadingProblem.objects.get(id=sub_id, passage=passage)
                        reading_problem.problem = problem_text
                        reading_problem.order = idx
                        reading_problem.save()

                        # Update answers
                        answers = reading_problem.answers.order_by('order')
                        for opt_idx, (answer, opt_text) in enumerate(zip(answers, options)):
                            answer.answer = opt_text
                            answer.is_correct = (opt_idx == correct_index)
                            answer.save()

                        processed_sub_ids.add(reading_problem.id)
                    except ExamReadingProblem.DoesNotExist:
                        sub_id = None

                if not sub_id:
                    # Create new sub-question
                    reading_problem = ExamReadingProblem.objects.create(
                        passage=passage,
                        problem=problem_text,
                        order=idx
                    )

                    for opt_idx, opt_text in enumerate(options):
                        ExamReadingAnswer.objects.create(
                            reading_problem=reading_problem,
                            answer=opt_text,
                            is_correct=(opt_idx == correct_index),
                            order=opt_idx
                        )

                    processed_sub_ids.add(reading_problem.id)

            # Delete removed sub-questions
            delete_sub_ids = existing_sub_ids - processed_sub_ids
            if delete_sub_ids:
                ExamReadingProblem.objects.filter(id__in=delete_sub_ids).delete()

            return passage.id

        except ExamReadingPassage.DoesNotExist:
            existing_passage_id = None

    if not existing_passage_id:
        # Create new passage
        passage = ExamReadingPassage.objects.create(
            exam=exam,
            passage=passage_text
        )

        # Create sub-questions
        for idx, sub_q in enumerate(sub_questions):
            problem_text = sub_q.get('question_text', '')
            options = sub_q.get('options', [])
            correct_index = sub_q.get('correct_answer', 0)

            if not problem_text or len(options) < 4:
                continue

            reading_problem = ExamReadingProblem.objects.create(
                passage=passage,
                problem=problem_text,
                order=idx
            )

            for opt_idx, opt_text in enumerate(options):
                ExamReadingAnswer.objects.create(
                    reading_problem=reading_problem,
                    answer=opt_text,
                    is_correct=(opt_idx == correct_index),
                    order=opt_idx
                )

        return passage.id


def update_or_create_listening_question(exam, q_data, files, existing_passage_id=None):
    """Update existing listening passage or create new one"""
    audio_file_key = q_data.get('audio_file_key')
    sub_questions = q_data.get('sub_questions', [])
    has_existing_audio = q_data.get('has_existing_audio', False)

    if len(sub_questions) == 0:
        return None

    # Check if new audio file is uploaded
    new_audio_file = files.get(audio_file_key) if audio_file_key else None

    if existing_passage_id:
        # Update existing passage
        try:
            passage = ExamListeningPassage.objects.get(id=existing_passage_id, exam=exam)

            # Update audio file if new one is provided
            if new_audio_file:
                # Delete old audio file
                if passage.audio_file:
                    passage.audio_file.delete()
                passage.audio_file = new_audio_file

            passage.save()

            # Track existing sub-question IDs
            existing_sub_ids = set(passage.listening_problems.values_list('id', flat=True))
            processed_sub_ids = set()

            # Update or create sub-questions
            for idx, sub_q in enumerate(sub_questions):
                sub_id = sub_q.get('id')
                problem_text = sub_q.get('question_text', '')
                options = sub_q.get('options', [])
                correct_index = sub_q.get('correct_answer', 0)

                if not problem_text or len(options) < 4:
                    continue

                if sub_id:
                    # Update existing sub-question
                    try:
                        listening_problem = ExamListeningProblem.objects.get(id=sub_id, listening_passage=passage)
                        listening_problem.problem = problem_text
                        listening_problem.order = idx
                        listening_problem.save()

                        # Update answers
                        answers = listening_problem.answers.order_by('order')
                        for opt_idx, (answer, opt_text) in enumerate(zip(answers, options)):
                            answer.answer = opt_text
                            answer.is_correct = (opt_idx == correct_index)
                            answer.save()

                        processed_sub_ids.add(listening_problem.id)
                    except ExamListeningProblem.DoesNotExist:
                        sub_id = None

                if not sub_id:
                    # Create new sub-question
                    listening_problem = ExamListeningProblem.objects.create(
                        listening_passage=passage,
                        problem=problem_text,
                        order=idx
                    )

                    for opt_idx, opt_text in enumerate(options):
                        ExamListeningAnswer.objects.create(
                            listening_problem=listening_problem,
                            answer=opt_text,
                            is_correct=(opt_idx == correct_index),
                            order=opt_idx
                        )

                    processed_sub_ids.add(listening_problem.id)

            # Delete removed sub-questions
            delete_sub_ids = existing_sub_ids - processed_sub_ids
            if delete_sub_ids:
                ExamListeningProblem.objects.filter(id__in=delete_sub_ids).delete()

            return passage.id

        except ExamListeningPassage.DoesNotExist:
            existing_passage_id = None

    if not existing_passage_id:
        # Create new passage - audio file is required for new passages
        if not new_audio_file:
            return None

        passage = ExamListeningPassage.objects.create(
            exam=exam,
            audio_file=new_audio_file,
            title=f"Listening for {exam.name}"
        )

        # Create sub-questions
        for idx, sub_q in enumerate(sub_questions):
            problem_text = sub_q.get('question_text', '')
            options = sub_q.get('options', [])
            correct_index = sub_q.get('correct_answer', 0)

            if not problem_text or len(options) < 4:
                continue

            listening_problem = ExamListeningProblem.objects.create(
                listening_passage=passage,
                problem=problem_text,
                order=idx
            )

            for opt_idx, opt_text in enumerate(options):
                ExamListeningAnswer.objects.create(
                    listening_problem=listening_problem,
                    answer=opt_text,
                    is_correct=(opt_idx == correct_index),
                    order=opt_idx
                )

        return passage.id


@login_required(login_url='accounts:login')
def delete_exam(request, exam_id):
    """View for deleting an exam"""
    exam = get_object_or_404(Exam, id=exam_id)
    classroom_id = exam.classroom.id

    if exam.classroom.teacher != request.user.teacher_profile:
        messages.error(request, "شما مجاز به حذف این آزمون نیستید.")
        return redirect('institution:teacher_classes')

    if request.method == 'POST':
        try:
            with transaction.atomic():
                exam_name = exam.name

                # Check if exam has results (optional - you can allow or prevent deletion)
                result_count = ExamResult.objects.filter(exam=exam).count()

                if result_count > 0:
                    # Option 1: Prevent deletion if students have taken it
                    messages.warning(
                        request,
                        f"نمی‌توان آزمون '{exam_name}' را حذف کرد زیرا {result_count} دانش‌آموز در آن شرکت کرده‌اند."
                    )
                    return redirect('institution:class_dashboard', class_id=classroom_id)

                    # Option 2: Allow deletion and cascade delete results (uncomment if you want this)
                    # ExamResult.objects.filter(exam=exam).delete()

                # Delete the related audio file if one exists. listening_passage is
                # a OneToOne (related_name='listening_passage'); the old
                # `examlisteningpassage_set` accessor did not exist and raised
                # AttributeError, so no exam could ever be deleted.
                try:
                    lp = exam.listening_passage
                    if lp.audio_file:
                        lp.audio_file.delete(save=False)
                except ExamListeningPassage.DoesNotExist:
                    pass

                # Delete the exam (cascade will delete related questions)
                exam.delete()

                messages.success(request, f"آزمون '{exam_name}' با موفقیت حذف شد.")
                return redirect('institution:class_dashboard', class_id=classroom_id)

        except Exception as e:
            messages.error(request, f"خطا در حذف آزمون: {str(e)}")
            return redirect('institution:class_dashboard', class_id=classroom_id)

    # If GET request, redirect back
    messages.warning(request, "درخواست نامعتبر.")
    return redirect('institution:class_dashboard', class_id=classroom_id)


# Alternative version that allows deletion with results
@login_required(login_url='accounts:login')
def force_delete_exam(request, exam_id):
    """View for force deleting an exam (even with results)"""
    exam = get_object_or_404(Exam, id=exam_id)
    classroom_id = exam.classroom.id

    # Check if user is authorized
    if exam.classroom.teacher != request.user.teacher_profile:
        messages.error(request, "شما مجاز به حذف این آزمون نیستید.")
        return redirect('institution:teacher_classes')

    if request.method == 'POST':
        try:
            with transaction.atomic():
                exam_name = exam.name
                result_count = ExamResult.objects.filter(exam=exam).count()

                # Delete the related audio file if one exists (OneToOne accessor).
                try:
                    lp = exam.listening_passage
                    if lp.audio_file:
                        lp.audio_file.delete(save=False)
                except ExamListeningPassage.DoesNotExist:
                    pass

                # Delete exam (cascade deletes everything)
                exam.delete()

                if result_count > 0:
                    messages.success(
                        request,
                        f"آزمون '{exam_name}' و {result_count} نتیجه مرتبط با موفقیت حذف شد."
                    )
                else:
                    messages.success(request, f"آزمون '{exam_name}' با موفقیت حذف شد.")

                return redirect('institution:class_dashboard', class_id=classroom_id)

        except Exception as e:
            messages.error(request, f"خطا در حذف آزمون: {str(e)}")
            return redirect('institution:class_dashboard', class_id=classroom_id)

    messages.warning(request, "درخواست نامعتبر.")
    return redirect('institution:class_dashboard', class_id=classroom_id)