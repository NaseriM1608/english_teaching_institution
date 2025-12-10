from datetime import datetime, date

from django.core.exceptions import PermissionDenied
from django.http import HttpResponse, Http404
from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required


from Institution.models import *
import random

# Create your views here.

@login_required(login_url='accounts:login')
def display_mc_problems(request):

    user = request.user

    if user.user_type != 'S':
        raise PermissionDenied("Permission Denied")

    # Get all active tests
    tests = PlacementTest.objects.filter(is_active=True)
    if not tests.exists():
        return HttpResponse("No placement tests available.")

    # Pick one test once per student
    # If the student took no test, create TestResult
    student = user.student_profile

    test_result, created = TestResult.objects.get_or_create(
        student=student,
        defaults={'placement_test': random.choice(list(tests))}
    )

    # get MC problems for that test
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
def display_writing_problem(request, test_result_id):
    user = request.user
    if user.user_type !='S':
        raise PermissionDenied("Permission Denied")

    test_result = get_object_or_404(TestResult, id=test_result_id)
    problem = test_result.placement_test.writing_problem
    return render(
        request,
      'writing_problem.html',
      {
        'problem': problem,
        'test_result': test_result
      }
    )


@login_required(login_url='accounts:login')
def submit_writing_answer(request, test_result_id):

    if request.method != 'POST':
        return HttpResponse('Invalid request.')

    test_result = get_object_or_404(TestResult, id=test_result_id)


@login_required(login_url='accounts:login')
def display_reading_problems(request, test_result_id):
    user = request.user
    if user.user_type !='S':
        raise PermissionDenied("Permission Denied")
    test_result = get_object_or_404(TestResult, id=test_result_id)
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
    if user.user_type != 'S':
        raise PermissionDenied("Permission Denied")
    test_result = get_object_or_404(TestResult, id=test_result_id)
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
        'student', 'classroom'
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
            request.session['score_error'] = "Invalid score."
            return redirect('teacher_dashboard')

        enrollment.grade.listening_grade = listening_score
        enrollment.grade.reading_grade = reading_score
        enrollment.grade.writing_grade = writing_score
        enrollment.grade.mc_grade = mc_score
        enrollment.save()

        return redirect('teacher_dashboard')

    # No GET allowed — this view should only receive POST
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

    # GET request → load existing attendance for the date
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
