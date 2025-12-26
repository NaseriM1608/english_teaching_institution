import json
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

from Accounts.models import User
from Institution.forms import RequestPartnerForm
from Institution.models import *
import random
from api.main import evaluate_writing
from django.contrib.auth import logout


# Create your views here.

def home(request):
    user = request.user
    return render(request, 'home.html', {'user':user})


@login_required(login_url='accounts:login')
def display_writing_problems(request, test_result_id):
    user = request.user
    if user.user_type !='S':
        raise PermissionDenied("Permission Denied")

    test_result = get_o
    query1 = ('select * from institution_testresult where id = %s', test_result_id)

    student = user.student_profile

    query2 = 'select * from accounts_student join accounts_user on Accounts_user.id = Accounts_student.user_id'

    if test_result.student != student:
        raise PermissionDenied("Permission Denied")

    problems = test_result.placement_test.writing_problems.all()
    query3 = 'select * from institution_placementtest join institution_writingproblem on institution_placementtest.id = institution_writingproblem.writing_problems_id'
    return render(
        request,
        'writing_problems.html',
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
    query1 = ('select * from institution_testresult where id = %d', test_result_id)

    placement_test = test_result.placement_test


    deadline = test_result.test_date + timedelta(minutes=placement_test.duration_minutes)
    if timezone.now() > deadline:
        return redirect('display_level', test_result_id=test_result_id)

    problems = placement_test.writing_problems.all()
    query2 = ('select * from institution_placementtest'
              ' join institution_writingproblem'
              ' where institution_placementtest.id = institution_writingproblem.placement_test_id')

    answers = []

    for problem in problems:
        answer = request.POST.get(f'problem_{problem.id}')
        if not answer:
           continue
        else:
            answers.append(answer)
            WritingStudentAnswer.objects.create(
                test_result=test_result,
                writing_problem = problem,
                writing_answer = answer,
            )

    score, level = evaluate_writing(problems, answers)
    test_result.student_writing_level = level
    test_result.student_writing_score = score
    test_result.save()
    return redirect('display_reading_problems', test_result_id=test_result_id)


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
        return redirect('display_level', test_result_id=test_result_id)

    # Calculate remaining seconds (same as listening test)
    remaining_seconds = int((deadline - now).total_seconds())
    if remaining_seconds < 0:
        remaining_seconds = 0

    passage = test_result.placement_test.reading_passage
    problems = passage.reading_problems.all()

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
            'problems_json': json.dumps(problems_data),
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

    # Check deadline (same as listening test approach)
    deadline = test_result.test_date + timedelta(minutes=placement_test.duration_minutes)
    if timezone.now() > deadline:
        # Even if past deadline, allow submission (auto-submit case)
        pass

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
    test_result.student_reading_score = test_result.reading_score
    test_result.save()

    # Redirect to results page (same pattern as listening test)
    return redirect('display_listening_problems', test_result_id=test_result_id)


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
        return redirect('display_level', test_result_id=test_result_id)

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

    test_result = get_object_or_404(TestResult, id=test_result_id)
    placement_test = test_result.placement_test

    deadline = test_result.test_date + timedelta(minutes=placement_test.duration_minutes)
    if timezone.now() > deadline:
        return redirect('display_level', test_result_id=test_result_id)

    problems = test_result.placement_test.listening_passage.listening_problems.all()

    for problem in problems:
        selected_answer_id = request.POST.get(f'problem_{problem.id}')
        if selected_answer_id:
            selected = ListeningAnswer.objects.get(id=selected_answer_id)

            ListeningStudentAnswer.objects.create(
                test_result=test_result,
                listening_problem=problem,
                selected_answer=selected,
                is_correct=selected.is_correct
            )

    test_result.student_listening_score = (
                test_result.listening_score / test_result.listening_count * 100) if test_result.listening_count > 0 else 0
    test_result.save()

    return redirect('display_level', test_result_id=test_result_id)

@login_required(login_url='accounts:login')
def display_exam_mc_problems(request, exam_id):
    user = request.user

    if user.user_type != 'S':
        raise PermissionDenied("Permission Denied")

    exam = get_object_or_404(Exam, id=exam_id, is_active=True)
    student = user.student_profile
    query1 = 'select * from accounts_student join accounts_user on Accounts_user.id = Accounts_student.user_id'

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
        if selected_answer_id:
            selected = ExamMCAnswer.objects.filter(id=selected_answer_id).first()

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
        if selected_answer_id:

            selected = ExamReadingAnswer.objects.filter(id=selected_answer_id).first()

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
    query1 = 'select * from '

    for problem in problems:
        selected_answer_id = request.POST.get(f'problem_{problem.id}')
        if selected_answer_id:

            selected = ExamListeningAnswer.objects.filter(id=selected_answer_id).first()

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

    if not student.current_level:
        return redirect('institution:student_profile')

    enrollment = student.enrollments.filter(classroom__is_active=True).first()

    if enrollment:
        classroom = enrollment.classroom

    elif not enrollment:
        classes = Class.objects.filter(Q(is_active=True) & Q(level=student.current_level) & Q(sub_level=student.sub_level))
        return render(request, 'student_dashboard_2.html', {'classes': classes, 'student': student})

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

        grade, created = Grade.objects.get_or_create(
            enrollment = enrollment
        )

        grade.listening_grade = listening_score
        grade.reading_grade = reading_score
        grade.writing_grade = writing_score
        grade.mc_grade = mc_score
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
    return redirect('institution:student_dashboard')


@login_required(login_url='accounts:login')
def display_writings(request, class_id):
    user = request.user

    if user.user_type != 'T':
        raise PermissionDenied("Permission Denied")

    # Get the class and verify teacher ownership
    classroom = get_object_or_404(Class, id=class_id, teacher=user.teacher_profile)

    # Get all enrollments for this class
    enrollments = classroom.enrollments.all()

    # Get all exam results with writing answers for students in this class
    writing_submissions = []

    for enrollment in enrollments:
        # Get all exam results for this enrollment
        exam_results = enrollment.exam_results.all()

        for exam_result in exam_results:
            try:
                writing_answer = exam_result.writing_student_answer
                writing_submissions.append({
                    'student': enrollment.student,
                    'exam': exam_result.exam,
                    'exam_result': exam_result,
                    'writing_answer': writing_answer,
                    'submission_date': exam_result.exam_date
                })
            except ExamWritingStudentAnswer.DoesNotExist:
                # Student hasn't submitted writing for this exam
                continue

    return render(
        request,
        'display_writings.html',
        {
            'classroom': classroom,
            'writing_submissions': writing_submissions,
        }
    )


def post_news(request, class_id):
    if request.method != 'POST':
        return HttpResponse("Invalid request.")

    user = request.user
    teacher = user.teacher_profile
    classroom = Class.objects.filter(id = class_id).first()

    if classroom.teacher.id != teacher.id:
        raise PermissionDenied('Permission Denied.')

    content = request.POST.get('content')

    News.objects.create(
        classroom = classroom,
        content = content
    )

    messages.success(request, 'اطلاعیه با موفقیت ایجاد شد.')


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


def display_classes_for_teacher(request):
    user = request.user
    teacher = user.teacher_profile
    classes = Class.objects.filter(teacher__id=teacher.id)


@login_required(login_url='accounts:login')
def start_test(request):
    return render(request, 'start_test.html')
