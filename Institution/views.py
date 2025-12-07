from django.core.exceptions import PermissionDenied
from django.http import HttpResponse
from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required

from Accounts.models import User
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

