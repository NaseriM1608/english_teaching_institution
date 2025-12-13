import uuid
from datetime import datetime, date, timedelta

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse, Http404
from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.utils import timezone
from django.contrib import messages

import Accounts.models
from Institution.forms import RequestPartnerForm
from Institution.models import *
import random

# Create your views here.

@login_required(login_url='accounts:login')
def display_mc_problems(request):

    user = request.user

    if user.user_type != 'S':
        raise PermissionDenied("Permission Denied")

    tests = PlacementTest.objects.filter(is_active=True)
    if not tests.exists():
        return HttpResponse("No placement tests available.")

    student = user.student_profile

    test_result, created = TestResult.objects.get_or_create(
        student=student,
        defaults={'placement_test': random.choice(list(tests))}
    )
    if not created:
        return redirect('display_level', test_result_id=test_result.id)

    problems = test_result.placement_test.mc_problems.all()

    return render(
        request,
        'mc_problems.html',
        {
            'problems': problems,
            'test_result': test_result,
            'placement_test': test_result.placement_test,
        }
    )


@login_required(login_url='accounts:login')
def submit_mc_answers(request, test_result_id):
    if request.method != "POST":
        return HttpResponse("Invalid request.")

    test_result = get_object_or_404(TestResult, id=test_result_id)

    placement_test = test_result.placement_test

    deadline = test_result.test_date + timedelta(minutes=placement_test.duration_minutes)
    if timezone.now() > deadline:
        return redirect('display_level', test_result_id=test_result_id)

    problems = placement_test.mc_problems.all()

    for problem in problems:
        selected_answer_id = request.POST.get(f"problem_{problem.id}")
        if not selected_answer_id:
            continue

        selected = Answer.objects.get(id=selected_answer_id)

        StudentAnswer.objects.create(
            test_result=test_result,
            problem=problem,
            selected_answer=selected,
            is_correct=selected.is_correct
        )


    test_result.student_mc_score = test_result.mc_score
    test_result.save()
    return redirect('display_reading_problems', test_result_id=test_result_id)


@login_required(login_url='accounts:login')
def display_writing_problems(request, test_result_id):
    user = request.user
    if user.user_type !='S':
        raise PermissionDenied("Permission Denied")

    test_result = get_object_or_404(TestResult, id=test_result_id)

    student = user.student_profile

    if test_result.student != student:
        raise PermissionDenied("Permission Denied")

    problems = test_result.placement_test.writing_problems.all()
    return render(
        request,
      'writing_problem.html',
      {
        'problems': problems,
        'test_result': test_result
      }
    )


@login_required(login_url='accounts:login')
def submit_writing_answer(request, test_result_id):

    if request.method != 'POST':
        return HttpResponse('Invalid request.')

    test_result = get_object_or_404(TestResult, id=test_result_id)
    placement_test = test_result.placement_test

    deadline = test_result.test_date + timedelta(minutes=placement_test.duration_minutes)
    if timezone.now() > deadline:
        return redirect('display_level', test_result_id=test_result_id)

    problems = placement_test.writing_problems.all()

    for problem in problems:
        answer = request.POST.get(f'problem_{problem.id}')
        if not answer:
           continue
        else:
            score = evaluate_writing(problem, answer)
            WritingStudentAnswer.objects.create(
                test_result=test_result,
                writing_problem = problem,
                writing_answer = answer,
                ai_score = score,
            )
    test_result.save()
    return redirect('display_reading_problems', test_result_id=test_result_id)


@login_required(login_url='accounts:login')
def display_reading_problems(request, test_result_id):
    user = request.user
    if user.user_type !='S':
        raise PermissionDenied("Permission Denied")
    test_result = get_object_or_404(TestResult, id=test_result_id)

    student = user.student_profile

    if test_result.student != student:
        raise PermissionDenied("Permission Denied")

    passage = test_result.placement_test.reading_passage
    return render(
        request,
        'reading_problems.html',
        {
            'passage': passage,
            'test_result': test_result
        }
    )


@login_required(login_url='accounts:login')
def submit_reading_answers(request, test_result_id):
    if request.method != 'POST':
        return HttpResponse('Invalid request.')

    test_result = get_object_or_404(TestResult, id=test_result_id)
    placement_test = test_result.placement_test

    deadline = test_result.test_date + timedelta(minutes=placement_test.duration_minutes)
    if timezone.now() > deadline:
        return redirect('display_level', test_result_id=test_result_id)

    problems = placement_test.reading_passage.reading_problems.all()
    for problem in problems:
        selected_answer_id = request.POST.get(f"problem_{problem.id}")
        if not selected_answer_id:
            continue
        selected = ReadingAnswer.objects.get(id=selected_answer_id)

        ReadingStudentAnswer.objects.create(
            test_result=test_result,
            reading_problem=problem,
            selected_answer=selected,
            is_correct=selected.is_correct
        )

    test_result.student_reading_score = test_result.reading_score
    test_result.save()
    return HttpResponse(test_result.student_reading_score)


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
    return render(
        request,
        'listening_problems.html',
        {
            'passage': passage,
            'test_result': test_result
        }
    )


@login_required(login_url='accounts:login')
def submit_listening_answers(request, test_result_id):
    if request.method != 'POST':
        return HttpResponse('Invalid request.')

    test_result = get_object_or_404(TestResult, id=test_result_id)

    placement_test = test_result.placement_test

    deadline = test_result.test_date + timedelta(minutes=placement_test.duration_minutes)
    if timezone.now() > deadline:
        return redirect('display_level', test_result_id=test_result_id)

    problems = test_result.placement_test.listening_passage.listening_problems.all()
    for problem in problems:
        selected_answer_id = request.POST.get(f'problem_{problem.id}')
        if not selected_answer_id:
            continue
        selected = ListeningAnswer.objects.get(id=selected_answer_id)

        ListeningStudentAnswer.objects.create(
            test_result=test_result,
            listening_problem=problem,
            selected_answer=selected,
            is_correct=selected.is_correct
        )
    test_result.student_listening_score = test_result.listening_score
    test_result.save()
    return redirect('display_level', test_result_id=test_result_id)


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

    return render(
        request,
        'exam_mc_problems.html',
        {
            'problems': problems,
            'exam_result': exam_result,
            'exam': exam,
        }
    )


@login_required(login_url='accounts:login')
def submit_exam_mc_answers(request, exam_result_id):
    if request.method != "POST":
        return HttpResponse("Invalid request.")

    exam_result = get_object_or_404(ExamResult, id=exam_result_id)
    exam = exam_result.exam

    # Check deadline
    deadline = exam.classroom.exam_date + timedelta(minutes=exam.duration_minutes)
    if timezone.now() > deadline:
        return redirect('display_exam_level', exam_result_id=exam_result_id)

    problems = exam.mc_problems.all()

    for problem in problems:
        selected_answer_id = request.POST.get(f"problem_{problem.id}")
        if not selected_answer_id:
            continue

        selected = ExamMCAnswer.objects.get(id=selected_answer_id)

        ExamMCStudentAnswer.objects.create(
            exam_result=exam_result,
            problem=problem,
            selected_answer=selected,
            is_correct=selected.is_correct
        )

    exam_result.student_mc_score = (
                exam_result.mc_score / exam_result.mc_count * 100) if exam_result.mc_count > 0 else 0
    exam_result.save()

    return redirect('display_exam_reading_problems', exam_result_id=exam_result_id)


@login_required(login_url='accounts:login')
def display_exam_reading_problems(request, exam_result_id):
    user = request.user

    if user.user_type != 'S':
        raise PermissionDenied("Permission Denied")

    exam_result = get_object_or_404(ExamResult, id=exam_result_id)
    passage = exam_result.exam.reading_passage

    return render(
        request,
        'exam_reading_problems.html',
        {
            'passage': passage,
            'exam_result': exam_result
        }
    )


@login_required(login_url='accounts:login')
def submit_exam_reading_answers(request, exam_result_id):
    if request.method != 'POST':
        return HttpResponse('Invalid request.')

    exam_result = get_object_or_404(ExamResult, id=exam_result_id)
    exam = exam_result.exam

    # Check deadline
    deadline = exam.classroom.exam_date + timedelta(minutes=exam.duration_minutes)
    if timezone.now() > deadline:
        return redirect('display_exam_level', exam_result_id=exam_result_id)

    problems = exam.reading_passage.reading_problems.all()

    for problem in problems:
        selected_answer_id = request.POST.get(f"problem_{problem.id}")
        if not selected_answer_id:
            continue

        selected = ExamReadingAnswer.objects.get(id=selected_answer_id)

        ExamReadingStudentAnswer.objects.create(
            exam_result=exam_result,
            reading_problem=problem,
            selected_answer=selected,
            is_correct=selected.is_correct
        )

    exam_result.student_reading_score = (
                exam_result.reading_score / exam_result.reading_count * 100) if exam_result.reading_count > 0 else 0
    exam_result.save()

    return redirect('display_exam_writing_problem', exam_result_id=exam_result_id)


@login_required(login_url='accounts:login')
def display_exam_writing_problem(request, exam_result_id):
    user = request.user

    if user.user_type != 'S':
        raise PermissionDenied("Permission Denied")

    exam_result = get_object_or_404(ExamResult, id=exam_result_id)
    problem = exam_result.exam.writing_problem

    return render(
        request,
        'exam_writing_problem.html',
        {
            'problem': problem,
            'exam_result': exam_result
        }
    )


@login_required(login_url='accounts:login')
def submit_exam_writing_answer(request, exam_result_id):
    if request.method != 'POST':
        return HttpResponse('Invalid request.')

    exam_result = get_object_or_404(ExamResult, id=exam_result_id)
    exam = exam_result.exam

    # Check deadline
    deadline = exam.classroom.exam_date + timedelta(minutes=exam.duration_minutes)
    if timezone.now() > deadline:
        return redirect('display_exam_level', exam_result_id=exam_result_id)

    writing_answer = request.POST.get('writing_answer', '')

    if writing_answer:
        ExamWritingStudentAnswer.objects.create(
            exam_result=exam_result,
            writing_problem=exam.writing_problem,
            writing_answer=writing_answer
        )

    return redirect('display_exam_listening_problems', exam_result_id=exam_result_id)


@login_required(login_url='accounts:login')
def display_exam_listening_problems(request, exam_result_id):
    user = request.user

    if user.user_type != 'S':
        raise PermissionDenied("Permission Denied")

    exam_result = get_object_or_404(ExamResult, id=exam_result_id)
    passage = exam_result.exam.listening_passage

    return render(
        request,
        'exam_listening_problems.html',
        {
            'passage': passage,
            'exam_result': exam_result
        }
    )


@login_required(login_url='accounts:login')
def submit_exam_listening_answers(request, exam_result_id):
    if request.method != 'POST':
        return HttpResponse('Invalid request.')

    exam_result = get_object_or_404(ExamResult, id=exam_result_id)
    exam = exam_result.exam

    # Check deadline
    deadline = exam.classroom.exam_date + timedelta(minutes=exam.duration_minutes)
    if timezone.now() > deadline:
        return redirect('display_exam_level', exam_result_id=exam_result_id)

    problems = exam.listening_passage.listening_problems.all()

    for problem in problems:
        selected_answer_id = request.POST.get(f'problem_{problem.id}')
        if not selected_answer_id:
            continue

        selected = ExamListeningAnswer.objects.get(id=selected_answer_id)

        ExamListeningStudentAnswer.objects.create(
            exam_result=exam_result,
            listening_problem=problem,
            selected_answer=selected,
            is_correct=selected.is_correct
        )

    exam_result.student_listening_score = (
                exam_result.listening_score / exam_result.listening_count * 100) if exam_result.listening_count > 0 else 0
    exam_result.save()

    # Finalize the exam
    exam_result.finalize_exam()

    return redirect('display_exam_results', exam_result_id=exam_result_id)


@login_required(login_url='accounts:login')
def display_exam_results(request, exam_result_id):
    user = request.user

    if user.user_type != 'S':
        raise PermissionDenied("Permission Denied")

    exam_result = get_object_or_404(ExamResult, id=exam_result_id)

    return render(
        request,
        'exam_results.html',
        {
            'exam_result': exam_result,
            'exam': exam_result.exam,
        }
    )


@login_required(login_url='accounts:login')
def student_dashboard(request):
    user = request.user
    if user.user_type != 'S':
        raise PermissionDenied('Permission Denied')

    student = user.student_profile
    classroom = student.classroom

    enrollment = student.enrollments.filter(classroom=classroom).first()

    attendance_records = []
    if enrollment:
        attendance_records = enrollment.attendance_records.all()

    return render(
        request,
        'student_dashboard.html',
        {
            'student': student,
            'classroom': classroom,
            'enrollment': enrollment,
            'attendance_records': attendance_records
        }
    )


@login_required(login_url='accounts:login')
def teacher_dashboard(request):
    user = request.user
    if user.user_type != 'T':
        raise PermissionDenied("Permission Denied")

    teacher = user.teacher_profile
    classes = Class.objects.filter(teacher=teacher)
    enrollments = Enrollment.objects.filter(classroom__in=classes).select_related(
        'student', 'classroom', 'student__user', 'classroom__teacher__user'
    )

    return render(
        request,
        'teacher_dashboard.html',
        {
            'teacher': teacher,
            'classes': classes,
            'enrollments': enrollments
        }
    )


@login_required(login_url='accounts:login')
def update_student_score(request, enrollment_id):
    user = request.user
    if user.user_type != 'T':
        raise PermissionDenied("Permission denied")

    teacher = user.teacher_profile
    enrollment = get_object_or_404(Enrollment, id=enrollment_id)

    # Permission check
    if enrollment.classroom.teacher_id != teacher.id:
        raise PermissionDenied("You are not the teacher of this class.")

    if request.method == 'POST':
        try:
            listening_score = int(request.POST.get('listening_score'))
            reading_score = int(request.POST.get('reading_score'))
            writing_score = int(request.POST.get('writing_score'))
            mc_score = int(request.POST.get('mc_score'))
        except (TypeError, ValueError):
            request.session['score_error'] = "نمره نامعتبر است."
            return redirect('teacher_dashboard')

        enrollment.grade.listening_grade = listening_score
        enrollment.grade.reading_grade = reading_score
        enrollment.grade.writing_grade = writing_score
        enrollment.grade.mc_grade = mc_score
        enrollment.save()

        return redirect('teacher_dashboard')

    raise Http404("Invalid request")


@login_required(login_url='accounts:login')
def take_attendance(request, class_id):
    user = request.user
    if user.user_type != 'T':
        raise PermissionDenied("Permission Denied")

    teacher = user.teacher_profile

    classroom = get_object_or_404(Class, id=class_id, teacher=teacher)

    enrollments = Enrollment.objects.filter(classroom=classroom)

    selected_date = request.GET.get('date')
    if selected_date:
        date_obj = datetime.strptime(selected_date, "%Y-%m-%d").date()
    else:
        date_obj = date.today()

    if request.method == "POST":
        for enrollment in enrollments:
            field_name = f"attendance_{enrollment.id}"
            status = request.POST.get(field_name, "A")

            # Create or update
            Attendance.objects.update_or_create(
                enrollment=enrollment,
                date=date_obj,
                defaults={
                    "status": status,
                    "marked_by": teacher
                }
            )

        return redirect("teacher_dashboard")

    attendance_map = {
        a.enrollment_id: a.status
        for a in Attendance.objects.filter(enrollment__in=enrollments, date=date_obj)
    }

    return render(
        request,
        "take_attendance.html",
        {
            "classroom": classroom,
            "enrollments": enrollments,
            "date": date_obj,
            "attendance_map": attendance_map
        }
    )


@login_required(login_url='accounts:login')
def partner_up(request):
    user = request.user
    if user.user_type != 'S':
        raise PermissionDenied("Permission Denied")

    student = user.student_profile

    if not student.placement_test:
        return render(request, 'placement_test_first.html')

    # Student already in partner group?
    if PartnerGroup.objects.filter(
        Q(student1=student) | Q(student2=student)
    ).exists():
        return redirect("partnership_dashboard")

    if request.method == "POST":
        form = RequestPartnerForm(request.POST)
        if not form.is_valid():
            return render(request, "partner_up.html", {"form": form})

        # Ensure student doesn't already have a pending request
        old_request = getattr(student, "partner_request", None)
        if old_request and old_request.status == "P":
            return redirect("partnership_pending")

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

            # Filter overlapping availability (any common day)
            day_overlap_filter = Q(
                monday=req.monday, tuesday=req.tuesday,
                wednesday=req.wednesday, thursday=req.thursday,
                friday=req.friday, saturday=req.saturday, sunday=req.sunday
            )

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

                return redirect("partnership_dashboard")

            # No match → save request as pending
            req.status = "P"
            req.save()
            return render(request, "partnership_pending.html")

    # GET request
    form = RequestPartnerForm()
    return render(request, "partner_up.html", {"form": form})


@login_required(login_url='accounts:login')
def cancel_partnership(request):
    student = request.user.student_profile

    # Find the active group
    group = PartnerGroup.objects.filter(
        Q(student1=student) | Q(student2=student)
    ).first()

    if not group:
        return redirect("partner_up")  # Nothing to cancel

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
    return redirect("partner_up")


@login_required(login_url='accounts:login')
def partnership_dashboard(request):
    student = request.user.student_profile
    partner_group = PartnerGroup.objects.filter(Q(student1__id=student.id) | Q(student2__id = student.id)).first()
    return render(request, 'partnership_dashboard.html', {'partner': partner_group})


@login_required(login_url='accounts:login')
def enroll_to_class(request, class_id):
    user = request.user

    if user.user_type != 'S':
        raise PermissionDenied('Permission Denied')

    student = user.student_profile
    classroom = get_object_or_404(Class, id=class_id)
    classes = Class.objects.all()

    if classroom.enrollments.count() >= classroom.capacity:
        messages.warning(request, 'ظرفیت این کلاس به اتمام رسیده است.')
        return render(request, 'classes.html', {'classes': classes})

    active_enrollment = Enrollment.objects.filter(
        student=student,
        classroom__is_active=True
    ).first()

    if active_enrollment:
        messages.warning(request, 'کلاس کنونی شما هنوز به اتمام نرسیده است.')
        return render(request, 'classes.html', {'classes': classes})

    if Enrollment.objects.filter(student=student, classroom=classroom).exists():
        messages.warning(request, 'شما قبلا در این کلاس ثبت نام کرده‌اید.')
        return render(request, 'classes.html', {'classes': classes})

    Enrollment.objects.create(
        student=student,
        classroom=classroom
    )

    messages.success(request, 'عملیات با موفقیت انجام شد.')
    return render(request, 'classes.html', {'classes': classes})







