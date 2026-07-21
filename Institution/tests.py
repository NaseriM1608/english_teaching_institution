import datetime
from unittest.mock import MagicMock

import pytest
from django.urls import reverse

from django.utils import timezone

from Accounts.models import User, Teacher, Student
from Institution.models import (
    TestResult as PlacementResult, Enrollment, Exam, ExamResult, Grade, Attendance,
    RequestPartner, PartnerGroup, ExamWritingProblem, ExamWritingStudentAnswer,
    PlacementTest, WritingProblem, ReadingPassage, ReadingProblem, ReadingAnswer,
    ExamMCProblem, ExamMCAnswer, ListeningPassage, ListeningProblem, ListeningAnswer,
    ExamListeningPassage, ExamListeningProblem, ExamListeningAnswer, ExamReadingPassage,
)
import Institution.views as institution_views


def _make_student(phone, level='B1'):
    user = User.objects.create_user(phone, password='pass12345', user_type='S')
    return Student.objects.create(user=user, current_level=level, sub_level=1)


# ============ pure logic (no DB) ============

@pytest.mark.parametrize('score,level', [
    (0, 'A1'), (25, 'A1'), (26, 'A2'), (40, 'A2'), (41, 'B1'), (60, 'B1'),
    (61, 'B2'), (75, 'B2'), (76, 'C1'), (90, 'C1'), (91, 'C2'), (100, 'C2'),
])
def test_calculate_level_boundaries(score, level):
    assert PlacementResult().calculate_level(score) == level


def test_calculate_weighted_score():
    tr = PlacementResult(student_writing_score=100, student_reading_score=50,
                         student_listening_score=0)
    assert tr.calculate_weighted_score() == pytest.approx(100 * 0.4 + 50 * 0.3)


def test_evaluate_writing_parse_robustness(monkeypatch):
    # H8: a non-numeric / wrapped / out-of-range reply must not crash grading.
    import api.main as m
    fake_client = MagicMock()
    monkeypatch.setattr(m, 'get_client', lambda: fake_client)

    def reply(text):
        r = MagicMock()
        r.choices[0].message.content = text
        return r

    cases = [
        ('{"score": 87, "feedback": "خوب بود"}', 87.0, 'خوب بود'),  # structured JSON
        ('87', 87.0, ''),                 # bare number fallback
        ('score is 82', 82.0, ''),        # number embedded in text
        ('bad', 0.0, ''),                 # non-numeric -> 0
        ('150', 100.0, ''),               # clamp to 100
    ]
    for text, expected_score, expected_fb in cases:
        fake_client.chat.completions.create.return_value = reply(text)
        score, level, feedback = m.evaluate_writing(['Q'], ['A'])
        assert score == expected_score
        assert feedback == expected_fb


def test_evaluate_writing_retries_then_raises(monkeypatch):
    # Transient failures are retried; a persistent failure raises (caller degrades).
    import api.main as m
    monkeypatch.setattr(m.time, 'sleep', lambda *_: None)  # don't actually wait
    fake_client = MagicMock()
    fake_client.chat.completions.create.side_effect = RuntimeError('boom')
    monkeypatch.setattr(m, 'get_client', lambda: fake_client)

    with pytest.raises(RuntimeError):
        m.evaluate_writing(['Q'], ['A'])
    assert fake_client.chat.completions.create.call_count == m.MAX_RETRIES


# ============ models (DB) ============

@pytest.mark.django_db
def test_class_save_generates_meeting_link(teacher, make_class):
    assert 'meet.jit.si' in make_class(teacher).meeting_link


@pytest.mark.django_db
def test_enrollment_final_grade_weighting(teacher, student, make_class):
    classroom = make_class(teacher)
    enr = Enrollment.objects.create(student=student, classroom=classroom)
    mid = Exam.objects.create(classroom=classroom, name='M', exam_type='M')
    fin = Exam.objects.create(classroom=classroom, name='F', exam_type='F')
    ExamResult.objects.create(enrollment=enr, exam=mid, total_score=50)
    ExamResult.objects.create(enrollment=enr, exam=fin, total_score=100)
    assert enr.final_grade == pytest.approx(50 * 0.4 + 100 * 0.6)


@pytest.mark.django_db
def test_grade_final_grade_capped_at_100(teacher, student, make_class):
    enr = Enrollment.objects.create(student=student, classroom=make_class(teacher))
    grade = Grade.objects.create(
        enrollment=enr, listening_grade=20, writing_grade=20, reading_grade=30,
        mc_grade=20, class_activity_grade=10, teacher_extra_grade=5,  # sums to 105
    )
    assert grade.final_grade() == 100


@pytest.mark.django_db
def test_finalize_exam_sets_total_and_graded(teacher, student, make_class):
    enr = Enrollment.objects.create(student=student, classroom=make_class(teacher))
    exam = Exam.objects.create(classroom=enr.classroom, name='M', exam_type='M')
    # A full four-part exam: weights sum to 1.0, so the total equals the scores.
    ExamMCProblem.objects.create(exam=exam, problem='q')
    ExamReadingPassage.objects.create(exam=exam, passage='p')
    ExamListeningPassage.objects.create(exam=exam, audio_file='x.mp3')
    ExamWritingProblem.objects.create(exam=exam, problem='w')
    result = ExamResult.objects.create(
        enrollment=enr, exam=exam, student_mc_score=100, student_reading_score=100,
        student_listening_score=100, student_writing_score=100,
    )
    result.finalize_exam()
    assert result.is_graded is True
    assert result.total_score == pytest.approx(100)  # weights sum to 1.0


@pytest.mark.django_db
def test_finalize_exam_normalizes_over_present_sections(teacher, student, make_class):
    """A teacher may omit a section. The exam must be scored out of the parts it
    actually has, so acing the present sections isn't capped by a missing one."""
    enr = Enrollment.objects.create(student=student, classroom=make_class(teacher))
    exam = Exam.objects.create(classroom=enr.classroom, name='F', exam_type='F')
    # Only reading + writing exist (no MC, no listening).
    ExamReadingPassage.objects.create(exam=exam, passage='p')
    ExamWritingProblem.objects.create(exam=exam, problem='w')
    result = ExamResult.objects.create(
        enrollment=enr, exam=exam, student_reading_score=80, student_writing_score=90,
    )
    result.finalize_exam()
    # 0.3 reading + 0.3 writing, re-normalized -> plain average of the two.
    assert result.total_score == pytest.approx((80 + 90) / 2)
    assert result.is_graded is True


@pytest.mark.django_db
def test_exam_writing_answer_ai_fields(teacher, student, make_class):
    # H3 regression: ai_score / ai_feedback exist and __str__ works.
    enr = Enrollment.objects.create(student=student, classroom=make_class(teacher))
    exam = Exam.objects.create(classroom=enr.classroom, name='F', exam_type='F')
    result = ExamResult.objects.create(enrollment=enr, exam=exam)
    problem = ExamWritingProblem.objects.create(exam=exam, problem='Write.')
    answer = ExamWritingStudentAnswer.objects.create(
        exam_result=result, writing_problem=problem, writing_answer='hi',
        ai_score=88, ai_feedback='good',
    )
    assert answer.ai_score == 88
    assert 'Score' in str(answer)


# ============ views (DB) ============

@pytest.mark.django_db
def test_get_student_scores_ownership(client, teacher, student, make_class):
    # C4 regression: only the owning teacher may read a student's scores.
    classroom = make_class(teacher)
    Enrollment.objects.create(student=student, classroom=classroom)
    url = reverse('institution:get_student_scores',
                  kwargs={'student_id': student.id, 'class_id': classroom.id})

    client.force_login(teacher.user)
    assert client.get(url).status_code == 200

    other = Teacher.objects.create(
        user=User.objects.create_user('09110000099', password='x', user_type='T'))
    client.force_login(other.user)
    assert client.get(url).status_code == 403

    client.force_login(student.user)
    assert client.get(url).status_code == 403


@pytest.mark.django_db
def test_enroll_to_class_capacity_enforced(client, teacher, make_class):
    classroom = make_class(teacher, capacity=1)
    Enrollment.objects.create(student=_make_student('09120000021'), classroom=classroom)
    s2 = _make_student('09120000022')
    client.force_login(s2.user)
    resp = client.post(reverse('institution:enroll_to_class', kwargs={'class_id': classroom.id}))
    assert resp.status_code == 302
    assert not Enrollment.objects.filter(student=s2, classroom=classroom).exists()


@pytest.mark.django_db
def test_enroll_to_class_success(client, teacher, make_class):
    classroom = make_class(teacher, capacity=5)
    s = _make_student('09120000023')
    client.force_login(s.user)
    resp = client.post(reverse('institution:enroll_to_class', kwargs={'class_id': classroom.id}))
    assert resp.status_code == 302
    assert Enrollment.objects.filter(student=s, classroom=classroom).exists()


@pytest.mark.django_db
def test_take_attendance_creates_and_is_idempotent(client, teacher, student, make_class):
    # H4 regression: sets a date, renders the template, and re-submitting updates.
    classroom = make_class(teacher)
    enr = Enrollment.objects.create(student=student, classroom=classroom)
    client.force_login(teacher.user)
    url = reverse('institution:take_attendance', kwargs={'class_id': classroom.id})

    assert client.get(url).status_code == 200  # template now exists

    assert client.post(url, {f'attendance_{enr.id}': 'P'}).status_code == 302
    assert Attendance.objects.filter(enrollment=enr, status='P').count() == 1

    assert client.post(url, {f'attendance_{enr.id}': 'A'}).status_code == 302
    assert Attendance.objects.filter(enrollment=enr).count() == 1  # no duplicate row
    assert Attendance.objects.get(enrollment=enr).status == 'A'


@pytest.mark.django_db
def test_partner_up_matches_two_students(client, teacher):
    s1 = _make_student('09120000031')
    s2 = _make_student('09120000032')
    RequestPartner.objects.create(
        student=s2, monday=True, start_time=datetime.time(18, 0),
        end_time=datetime.time(20, 0), status='P',
    )
    client.force_login(s1.user)
    client.post(reverse('institution:partner_up'),
                {'monday': 'on', 'start_time': '18:00', 'end_time': '20:00'})
    assert PartnerGroup.objects.filter(student1=s1, student2=s2).exists()


@pytest.mark.django_db
def test_partner_up_matches_on_shared_day_not_identical_pattern(client):
    # Logic fix: any common day should match, not an identical day pattern.
    s1 = _make_student('09120000041')
    s2 = _make_student('09120000042')
    RequestPartner.objects.create(  # available Mon + Tue
        student=s2, monday=True, tuesday=True, start_time=datetime.time(18, 0),
        end_time=datetime.time(20, 0), status='P',
    )
    client.force_login(s1.user)
    client.post(reverse('institution:partner_up'),  # available Mon + Wed (shares Mon)
                {'monday': 'on', 'wednesday': 'on', 'start_time': '18:00', 'end_time': '20:00'})
    assert PartnerGroup.objects.filter(student1=s1, student2=s2).exists()


@pytest.mark.django_db
def test_teacher_dashboard_renders_aggregate_page(client, teacher):
    # teacher_dashboard is now a real aggregate page (it used to 500, then redirect).
    client.force_login(teacher.user)
    resp = client.get(reverse('institution:teacher_dashboard'))
    assert resp.status_code == 200
    for key in ('sessions_today', 'weekly_hours', 'total_students',
                'total_active', 'today_sessions'):
        assert key in resp.context


@pytest.mark.django_db
def test_delete_exam_requires_owner(client, teacher, make_class):
    classroom = make_class(teacher)
    exam = Exam.objects.create(classroom=classroom, name='M', exam_type='M')
    other = Teacher.objects.create(
        user=User.objects.create_user('09110000088', password='x', user_type='T'))
    client.force_login(other.user)
    resp = client.post(reverse('institution:delete_exam', kwargs={'exam_id': exam.id}))
    assert resp.status_code == 302
    assert Exam.objects.filter(id=exam.id).exists()  # not deleted by a non-owner


@pytest.mark.django_db
def test_display_level_404_without_result(client, student):
    # H5 regression: raises Http404 instead of returning the class.
    client.force_login(student.user)
    assert client.get(reverse('institution:display_level')).status_code == 404


@pytest.mark.django_db
def test_display_writing_problems_no_active_test_404(client, student):
    # H9 regression: no active PlacementTest -> 404 rather than AttributeError.
    client.force_login(student.user)
    assert client.get(reverse('institution:display_writing_problems')).status_code == 404


# ============ scoring flows (DB) ============

@pytest.mark.django_db
def test_submit_writing_answer_scores(client, student, monkeypatch):
    # H8: answered-only alignment + score persisted (AI call mocked).
    pt = PlacementTest.objects.create(name='PT')
    wp = WritingProblem.objects.create(placement_test=pt, problem='Describe your day.')
    tr = PlacementResult.objects.create(student=student, placement_test=pt)
    monkeypatch.setattr(institution_views, 'evaluate_writing', lambda q, a: (75.0, 'B2', 'خوب'))
    client.force_login(student.user)
    resp = client.post(
        reverse('institution:submit_writing_answer', kwargs={'test_result_id': tr.id}),
        {f'problem_{wp.id}': 'My day was good.'},
    )
    assert resp.status_code == 302
    tr.refresh_from_db()
    assert tr.student_writing_score == 75.0
    assert tr.student_writing_level == 'B2'
    # feedback persisted onto the answer row
    assert tr.writing_student_answers.first().ai_feedback == 'خوب'


@pytest.mark.django_db
def test_submit_reading_answers_scores(client, student):
    pt = PlacementTest.objects.create(name='PT')
    passage = ReadingPassage.objects.create(placement_test=pt, passage='text')
    prob = ReadingProblem.objects.create(passage=passage, problem='Q1')
    correct = ReadingAnswer.objects.create(reading_problem=prob, answer='right', is_correct=True)
    ReadingAnswer.objects.create(reading_problem=prob, answer='wrong', is_correct=False)
    tr = PlacementResult.objects.create(student=student, placement_test=pt)
    client.force_login(student.user)
    resp = client.post(
        reverse('institution:submit_reading_answers', kwargs={'test_result_id': tr.id}),
        {f'problem_{prob.id}': str(correct.id)},
    )
    assert resp.status_code == 302
    tr.refresh_from_db()
    assert tr.student_reading_score == 100.0  # 1 of 1 correct


@pytest.mark.django_db
def test_submit_exam_mc_answers_scores(client, teacher, student, make_class):
    classroom = make_class(teacher)
    enr = Enrollment.objects.create(student=student, classroom=classroom)
    exam = Exam.objects.create(classroom=classroom, name='M', exam_type='M',
                               scheduled_date=timezone.now())
    prob = ExamMCProblem.objects.create(exam=exam, problem='Q')
    correct = ExamMCAnswer.objects.create(problem=prob, answer='a', is_correct=True)
    ExamMCAnswer.objects.create(problem=prob, answer='b', is_correct=False)
    result = ExamResult.objects.create(enrollment=enr, exam=exam)
    client.force_login(student.user)
    resp = client.post(
        reverse('institution:submit_exam_mc_answers', kwargs={'exam_result_id': result.id}),
        {f'problem_{prob.id}': str(correct.id)},
    )
    assert resp.status_code == 302
    result.refresh_from_db()
    assert result.student_mc_score == 100.0


@pytest.mark.django_db
def test_create_exam_builds_mcq(client, teacher, make_class):
    import json
    classroom = make_class(teacher)
    client.force_login(teacher.user)
    questions = [{'type': 'mcq', 'question_text': '2+2?',
                  'options': ['3', '4', '5', '6'], 'correct_answer': 1}]
    resp = client.post(
        reverse('institution:create_exam', kwargs={'classroom_id': classroom.id}),
        {'exam_type': 'M', 'scheduled_date': '2026-05-01T10:00',
         'questions_data': json.dumps(questions)},
    )
    assert resp.status_code == 302
    exam = Exam.objects.get(classroom=classroom)
    assert ExamMCProblem.objects.filter(exam=exam).count() == 1
    assert ExamMCAnswer.objects.filter(problem__exam=exam, is_correct=True).count() == 1


@pytest.mark.django_db
def test_create_exam_rejects_non_owner(client, teacher, make_class):
    classroom = make_class(teacher)
    other = Teacher.objects.create(
        user=User.objects.create_user('09110000077', password='x', user_type='T'))
    client.force_login(other.user)
    resp = client.post(
        reverse('institution:create_exam', kwargs={'classroom_id': classroom.id}),
        {'exam_type': 'M', 'scheduled_date': '2026-05-01T10:00', 'questions_data': '[]'},
    )
    assert resp.status_code == 302
    assert not Exam.objects.filter(classroom=classroom).exists()


@pytest.mark.django_db
def test_submit_listening_answers_scores(client, student):
    pt = PlacementTest.objects.create(name='PT')
    passage = ListeningPassage.objects.create(placement_test=pt, audio_file='x.mp3')
    prob = ListeningProblem.objects.create(listening_passage=passage, problem='Q')
    correct = ListeningAnswer.objects.create(listening_problem=prob, answer='a', is_correct=True)
    ListeningAnswer.objects.create(listening_problem=prob, answer='b', is_correct=False)
    tr = PlacementResult.objects.create(student=student, placement_test=pt)
    client.force_login(student.user)
    resp = client.post(
        reverse('institution:submit_listening_answers', kwargs={'test_result_id': tr.id}),
        {f'problem_{prob.id}': str(correct.id)},
    )
    assert resp.status_code == 302
    tr.refresh_from_db()
    assert tr.student_listening_score == 100.0


@pytest.mark.django_db
def test_submit_exam_listening_finalizes(client, teacher, student, make_class):
    classroom = make_class(teacher)
    enr = Enrollment.objects.create(student=student, classroom=classroom)
    exam = Exam.objects.create(classroom=classroom, name='F', exam_type='F',
                               scheduled_date=timezone.now())
    passage = ExamListeningPassage.objects.create(exam=exam, audio_file='x.mp3')
    prob = ExamListeningProblem.objects.create(listening_passage=passage, problem='Q')
    correct = ExamListeningAnswer.objects.create(listening_problem=prob, answer='a', is_correct=True)
    ExamListeningAnswer.objects.create(listening_problem=prob, answer='b', is_correct=False)
    result = ExamResult.objects.create(enrollment=enr, exam=exam)
    client.force_login(student.user)
    resp = client.post(
        reverse('institution:submit_exam_listening_answers', kwargs={'exam_result_id': result.id}),
        {f'problem_{prob.id}': str(correct.id)},
    )
    assert resp.status_code == 302
    result.refresh_from_db()
    assert result.student_listening_score == 100.0
    assert result.is_graded is True  # finalize_exam ran


@pytest.mark.django_db
def test_taking_exam_skips_missing_reading_section(client, teacher, student, make_class):
    """Regression: teacher omits the reading part. Submitting MC used to redirect
    into the reading page, which 500ed on the absent reading_passage. Now it
    skips straight to the next section that exists (writing)."""
    classroom = make_class(teacher)
    enr = Enrollment.objects.create(student=student, classroom=classroom)
    exam = Exam.objects.create(classroom=classroom, name='M', exam_type='M',
                               scheduled_date=timezone.now())
    prob = ExamMCProblem.objects.create(exam=exam, problem='Q')
    correct = ExamMCAnswer.objects.create(problem=prob, answer='a', is_correct=True)
    ExamWritingProblem.objects.create(exam=exam, problem='Write.')  # reading intentionally absent
    result = ExamResult.objects.create(enrollment=enr, exam=exam)
    client.force_login(student.user)
    resp = client.post(
        reverse('institution:submit_exam_mc_answers', kwargs={'exam_result_id': result.id}),
        {f'problem_{prob.id}': str(correct.id)},
    )
    assert resp.status_code == 302
    assert resp.url == reverse('institution:display_exam_writing_problems',
                               kwargs={'exam_result_id': result.id})


@pytest.mark.django_db
def test_display_exam_reading_missing_section_redirects(client, teacher, student, make_class):
    """Hitting the reading page directly on an exam without a reading part
    redirects on rather than raising ExamReadingPassage.DoesNotExist."""
    classroom = make_class(teacher)
    enr = Enrollment.objects.create(student=student, classroom=classroom)
    exam = Exam.objects.create(classroom=classroom, name='M', exam_type='M',
                               scheduled_date=timezone.now())
    result = ExamResult.objects.create(enrollment=enr, exam=exam)
    client.force_login(student.user)
    resp = client.get(
        reverse('institution:display_exam_reading_problems', kwargs={'exam_result_id': result.id}))
    assert resp.status_code == 302  # skipped, did not 500


@pytest.mark.django_db
def test_taking_mc_only_exam_finalizes(client, teacher, student, make_class):
    """An exam with only a multiple-choice part: submitting it finalizes (no
    further sections exist) and is scored out of that one part."""
    classroom = make_class(teacher)
    enr = Enrollment.objects.create(student=student, classroom=classroom)
    exam = Exam.objects.create(classroom=classroom, name='F', exam_type='F',
                               scheduled_date=timezone.now())
    prob = ExamMCProblem.objects.create(exam=exam, problem='Q')
    correct = ExamMCAnswer.objects.create(problem=prob, answer='a', is_correct=True)
    ExamMCAnswer.objects.create(problem=prob, answer='b', is_correct=False)
    result = ExamResult.objects.create(enrollment=enr, exam=exam)
    client.force_login(student.user)
    resp = client.post(
        reverse('institution:submit_exam_mc_answers', kwargs={'exam_result_id': result.id}),
        {f'problem_{prob.id}': str(correct.id)},
    )
    assert resp.status_code == 302
    result.refresh_from_db()
    assert result.is_graded is True
    assert result.total_score == pytest.approx(100.0)  # scored out of MC alone


@pytest.mark.django_db
def test_edit_exam_updates_mcq(client, teacher, make_class):
    import json
    classroom = make_class(teacher)
    exam = Exam.objects.create(classroom=classroom, name='M', exam_type='M',
                               scheduled_date=timezone.now())
    prob = ExamMCProblem.objects.create(exam=exam, problem='old?', order=0)
    for i, letter in enumerate('abcd'):
        ExamMCAnswer.objects.create(problem=prob, answer=letter, is_correct=(i == 0), order=i)
    client.force_login(teacher.user)
    # GET renders the edit form (exercises serialize_exam_questions)
    assert client.get(reverse('institution:edit_exam', kwargs={'exam_id': exam.id})).status_code == 200
    # POST an edited version of the existing question
    questions = [{'type': 'mcq', 'id': prob.id, 'question_text': 'new?',
                  'options': ['w', 'x', 'y', 'z'], 'correct_answer': 2}]
    resp = client.post(
        reverse('institution:edit_exam', kwargs={'exam_id': exam.id}),
        {'exam_type': 'M', 'scheduled_date': '2026-05-02T10:00',
         'questions_data': json.dumps(questions)},
    )
    assert resp.status_code == 302
    prob.refresh_from_db()
    assert prob.problem == 'new?'


# ---------------------------------------------------------------------------
# Security regressions: ownership on test/exam endpoints (IDOR)
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_exam_submit_rejects_other_student(client, teacher, student, make_user, make_class):
    classroom = make_class(teacher)
    enr = Enrollment.objects.create(student=student, classroom=classroom)
    exam = Exam.objects.create(classroom=classroom, name='M', exam_type='M',
                               scheduled_date=timezone.now())
    prob = ExamMCProblem.objects.create(exam=exam, problem='Q')
    correct = ExamMCAnswer.objects.create(problem=prob, answer='a', is_correct=True)
    result = ExamResult.objects.create(enrollment=enr, exam=exam)

    intruder = make_user('09129999888', user_type='S')
    Student.objects.create(user=intruder, current_level='B1', sub_level=1)
    client.force_login(intruder)
    resp = client.post(
        reverse('institution:submit_exam_mc_answers', kwargs={'exam_result_id': result.id}),
        {f'problem_{prob.id}': str(correct.id)},
    )
    assert resp.status_code == 403
    result.refresh_from_db()
    assert result.student_mc_score == 0


@pytest.mark.django_db
def test_exam_display_rejects_other_student(client, teacher, student, make_user, make_class):
    classroom = make_class(teacher)
    enr = Enrollment.objects.create(student=student, classroom=classroom)
    exam = Exam.objects.create(classroom=classroom, name='M', exam_type='M',
                               scheduled_date=timezone.now())
    result = ExamResult.objects.create(enrollment=enr, exam=exam)

    intruder = make_user('09129999777', user_type='S')
    Student.objects.create(user=intruder, current_level='B1', sub_level=1)
    client.force_login(intruder)
    resp = client.get(
        reverse('institution:display_exam_reading_problems', kwargs={'exam_result_id': result.id}))
    assert resp.status_code == 403


@pytest.mark.django_db
def test_placement_submit_rejects_other_student(client, student, make_user):
    pt = PlacementTest.objects.create(name='PT')
    tr = PlacementResult.objects.create(student=student, placement_test=pt)

    intruder = make_user('09128888777', user_type='S')
    Student.objects.create(user=intruder, current_level='A1', sub_level=1)
    client.force_login(intruder)
    resp = client.post(reverse('institution:submit_writing_answer', args=[tr.id]), {})
    assert resp.status_code == 403


# ---------------------------------------------------------------------------
# Teacher writing review (exam writing is teacher-graded)
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_exam_writing_review_saves_score_and_refinalizes(client, teacher, student, make_class):
    classroom = make_class(teacher)
    enr = Enrollment.objects.create(student=student, classroom=classroom)
    exam = Exam.objects.create(classroom=classroom, name='M', exam_type='M',
                               scheduled_date=timezone.now())
    wp = ExamWritingProblem.objects.create(exam=exam, problem='Write about your day.')
    result = ExamResult.objects.create(enrollment=enr, exam=exam)
    ans = ExamWritingStudentAnswer.objects.create(
        exam_result=result, writing_problem=wp, writing_answer='hello world')

    client.force_login(teacher.user)
    resp = client.post(reverse('institution:exam_writing_answers', kwargs={'exam_id': exam.id}),
                       {f'score_{ans.id}': '80'})
    assert resp.status_code == 302
    result.refresh_from_db()
    assert result.student_writing_score == 80
    # This exam has only a writing part, so the total is scored out of writing
    # alone (= 80), not diluted by three sections that were never in the exam.
    assert result.total_score == pytest.approx(80)


@pytest.mark.django_db
def test_exam_writing_review_rejects_non_owner(client, teacher, student, make_class):
    classroom = make_class(teacher)
    exam = Exam.objects.create(classroom=classroom, name='M', exam_type='M',
                               scheduled_date=timezone.now())
    other = Teacher.objects.create(
        user=User.objects.create_user('09110000088', password='x', user_type='T'))
    client.force_login(other.user)
    resp = client.get(reverse('institution:exam_writing_answers', kwargs={'exam_id': exam.id}))
    assert resp.status_code == 403


# ---------------------------------------------------------------------------
# Grade unification + partner-pair normalization + Jalali filter
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_final_grade_includes_activity_and_extra(teacher, student, make_class):
    classroom = make_class(teacher)
    enr = Enrollment.objects.create(student=student, classroom=classroom)
    mid = Exam.objects.create(classroom=classroom, name='M', exam_type='M')
    fin = Exam.objects.create(classroom=classroom, name='F', exam_type='F')
    ExamResult.objects.create(enrollment=enr, exam=mid, total_score=50)
    ExamResult.objects.create(enrollment=enr, exam=fin, total_score=100)
    Grade.objects.create(enrollment=enr, class_activity_grade=10, teacher_extra_grade=5)
    # base 0.4*50 + 0.6*100 = 80, plus 15 extra points
    assert enr.final_grade == 95


@pytest.mark.django_db
def test_partner_group_normalizes_pair_order(student, make_user):
    other_user = make_user('09127777666', user_type='S')
    other = Student.objects.create(user=other_user, current_level='B1', sub_level=1)
    low, high = sorted([student, other], key=lambda s: s.id)
    group = PartnerGroup.objects.create(student1=high, student2=low,
                                        level='B1', meeting_link='https://meet.jit.si/x')
    assert group.student1_id < group.student2_id


def test_jalali_filter_formats_persian_date():
    from Institution.templatetags.jalali import jdate, jdatetime_full
    out = jdate(datetime.date(2026, 7, 14))
    assert 'تیر' in out and '1405' in out
    dt_out = jdatetime_full(datetime.datetime(2026, 7, 14, 14, 30))
    assert 'تیر' in dt_out and '14:30' in dt_out


# ---------------------------------------------------------------------------
# Teacher exam-answer viewer + calendar fix (2026-07-14)
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_exam_answers_shows_student_mc_answer(client, teacher, student, make_class):
    from Institution.models import ExamMCStudentAnswer
    classroom = make_class(teacher)
    enr = Enrollment.objects.create(student=student, classroom=classroom)
    exam = Exam.objects.create(classroom=classroom, name='M', exam_type='M',
                               scheduled_date=timezone.now())
    prob = ExamMCProblem.objects.create(exam=exam, problem='Capital of France?')
    ans = ExamMCAnswer.objects.create(problem=prob, answer='Paris', is_correct=True)
    result = ExamResult.objects.create(enrollment=enr, exam=exam, student_mc_score=100)
    ExamMCStudentAnswer.objects.create(exam_result=result, problem=prob,
                                       selected_answer=ans, is_correct=True)
    client.force_login(teacher.user)
    resp = client.get(reverse('institution:exam_answers', kwargs={'exam_id': exam.id}))
    assert resp.status_code == 200
    body = resp.content.decode()
    assert 'Capital of France?' in body and 'Paris' in body


@pytest.mark.django_db
def test_exam_answers_rejects_non_owner(client, teacher, make_class):
    classroom = make_class(teacher)
    exam = Exam.objects.create(classroom=classroom, name='M', exam_type='M',
                               scheduled_date=timezone.now())
    other = Teacher.objects.create(
        user=User.objects.create_user('09110000099', password='x', user_type='T'))
    client.force_login(other.user)
    resp = client.get(reverse('institution:exam_answers', kwargs={'exam_id': exam.id}))
    assert resp.status_code == 403


@pytest.mark.django_db
def test_teacher_calendar_shows_active_class_regardless_of_dates(client, teacher, make_class):
    # A class active today whose stored date window is entirely in the past must
    # still appear in the calendar (the old start/end filter hid it -> empty page).
    make_class(teacher, days=['saturday', 'monday'],
               start_date=datetime.date(2020, 1, 1), end_date=datetime.date(2020, 6, 1))
    client.force_login(teacher.user)
    resp = client.get(reverse('institution:teacher_calendar'))
    assert resp.status_code == 200
    assert len(resp.context['schedule']) == 2  # two session days


@pytest.mark.django_db
def test_teacher_settings_url_is_gone(client, teacher):
    # settings merged into profile: the old route must no longer resolve.
    from django.urls import NoReverseMatch
    client.force_login(teacher.user)
    with pytest.raises(NoReverseMatch):
        reverse('institution:teacher_settings')
    # profile page still renders and now carries the password form
    resp = client.get(reverse('institution:teacher_profile'))
    assert resp.status_code == 200
    body = resp.content.decode()
    assert 'name="curr_pass"' in body and 'name="new_pass"' in body


# ---------------------------------------------------------------------------
# Payments (mock gateway active because ZARINPAL_MERCHANT_ID is unset)
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_paid_class_enroll_starts_payment_not_enrollment(client, teacher, make_class):
    from Institution.models import Payment
    classroom = make_class(teacher, capacity=5, price=250000)
    s = _make_student('09120000041')
    client.force_login(s.user)
    resp = client.post(reverse('institution:enroll_to_class', kwargs={'class_id': classroom.id}))
    # redirected to the (mock) gateway URL, no enrollment yet, one pending payment
    assert resp.status_code == 302
    assert 'Authority=' in resp.url and 'Status=OK' in resp.url
    assert not Enrollment.objects.filter(student=s, classroom=classroom).exists()
    p = Payment.objects.get(student=s, classroom=classroom)
    assert p.status == 'P'


@pytest.mark.django_db
def test_payment_callback_success_creates_enrollment(client, teacher, make_class):
    from Institution.models import Payment
    classroom = make_class(teacher, capacity=5, price=250000)
    s = _make_student('09120000042')
    payment = Payment.objects.create(student=s, classroom=classroom, amount=250000,
                                     authority='MOCK-abc123')
    client.force_login(s.user)
    resp = client.get(reverse('institution:payment_callback'),
                      {'Authority': 'MOCK-abc123', 'Status': 'OK'})
    assert resp.status_code == 302
    payment.refresh_from_db()
    assert payment.status == 'S'
    assert payment.paid_at is not None
    assert Enrollment.objects.filter(student=s, classroom=classroom).exists()


@pytest.mark.django_db
def test_payment_callback_failure_no_enrollment(client, teacher, make_class):
    from Institution.models import Payment
    classroom = make_class(teacher, capacity=5, price=250000)
    s = _make_student('09120000043')
    Payment.objects.create(student=s, classroom=classroom, amount=250000, authority='MOCK-xyz')
    client.force_login(s.user)
    resp = client.get(reverse('institution:payment_callback'),
                      {'Authority': 'MOCK-xyz', 'Status': 'NOK'})
    assert resp.status_code == 302
    assert not Enrollment.objects.filter(student=s, classroom=classroom).exists()


@pytest.mark.django_db
def test_free_class_still_enrolls_directly(client, teacher, make_class):
    classroom = make_class(teacher, capacity=5, price=0)
    s = _make_student('09120000044')
    client.force_login(s.user)
    resp = client.post(reverse('institution:enroll_to_class', kwargs={'class_id': classroom.id}))
    assert resp.status_code == 302
    assert Enrollment.objects.filter(student=s, classroom=classroom).exists()


# ---------------------------------------------------------------------------
# Student self-review, certificate, payouts, join-window
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_student_exam_answers_rejects_other_student(client, teacher, student, make_user, make_class):
    classroom = make_class(teacher)
    enr = Enrollment.objects.create(student=student, classroom=classroom)
    exam = Exam.objects.create(classroom=classroom, name='M', exam_type='M',
                               scheduled_date=timezone.now())
    result = ExamResult.objects.create(enrollment=enr, exam=exam)
    intruder = make_user('09129990001', user_type='S')
    Student.objects.create(user=intruder, current_level='B1', sub_level=1)
    client.force_login(intruder)
    resp = client.get(reverse('institution:student_exam_answers',
                              kwargs={'exam_result_id': result.id}))
    assert resp.status_code == 403


@pytest.mark.django_db
def test_student_exam_answers_owner_ok(client, teacher, student, make_class):
    classroom = make_class(teacher)
    enr = Enrollment.objects.create(student=student, classroom=classroom)
    exam = Exam.objects.create(classroom=classroom, name='M', exam_type='M',
                               scheduled_date=timezone.now())
    result = ExamResult.objects.create(enrollment=enr, exam=exam, total_score=80)
    client.force_login(student.user)
    resp = client.get(reverse('institution:student_exam_answers',
                              kwargs={'exam_result_id': result.id}))
    assert resp.status_code == 200


@pytest.mark.django_db
def test_certificate_requires_final_grade(client, teacher, student, make_class):
    classroom = make_class(teacher)
    enr = Enrollment.objects.create(student=student, classroom=classroom)
    client.force_login(student.user)
    url = reverse('institution:certificate', kwargs={'enrollment_id': enr.id})
    # no exam results yet -> redirected away, no certificate
    assert client.get(url).status_code == 302

    # add finalized midterm+final -> certificate renders
    mid = Exam.objects.create(classroom=classroom, name='M', exam_type='M')
    fin = Exam.objects.create(classroom=classroom, name='F', exam_type='F')
    ExamResult.objects.create(enrollment=enr, exam=mid, total_score=60)
    ExamResult.objects.create(enrollment=enr, exam=fin, total_score=90)
    assert client.get(url).status_code == 200


@pytest.mark.django_db
def test_certificate_rejects_other_student(client, teacher, student, make_user, make_class):
    classroom = make_class(teacher)
    enr = Enrollment.objects.create(student=student, classroom=classroom)
    intruder = make_user('09129990002', user_type='S')
    Student.objects.create(user=intruder, current_level='B1', sub_level=1)
    client.force_login(intruder)
    resp = client.get(reverse('institution:certificate', kwargs={'enrollment_id': enr.id}))
    assert resp.status_code == 404  # not this student's enrollment


@pytest.mark.django_db
def test_teacher_payouts_computes_from_sessions(client, teacher, student, make_class):
    teacher.hourly_rate = 100000
    teacher.save()
    classroom = make_class(teacher)
    enr = Enrollment.objects.create(student=student, classroom=classroom)
    # two distinct session dates marked
    Attendance.objects.create(enrollment=enr, date=datetime.date(2026, 5, 1), status='P', marked_by=teacher)
    Attendance.objects.create(enrollment=enr, date=datetime.date(2026, 5, 3), status='P', marked_by=teacher)
    client.force_login(teacher.user)
    resp = client.get(reverse('institution:teacher_payouts'))
    assert resp.status_code == 200
    # 2 sessions x 2h x 100000 = 400000
    assert resp.context['total'] == pytest.approx(400000)


@pytest.mark.django_db
def test_class_can_join_now_window(teacher, make_class):
    from Institution.views import class_can_join_now, _PY_WEEKDAY_TO_DAY
    now = timezone.localtime()
    today_key = _PY_WEEKDAY_TO_DAY[now.weekday()]
    # session today at the current minute -> joinable
    c_today = make_class(teacher, days=[today_key], time=now.time().replace(second=0, microsecond=0))
    assert class_can_join_now(c_today, now) is True
    # session on no day -> not joinable
    c_none = make_class(teacher, days=[], time=now.time())
    assert class_can_join_now(c_none, now) is False


# ---------------------------------------------------------------------------
# Regressions: exam deletion (OneToOne accessor) + dashboard exam window
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_delete_exam_succeeds_for_owner(client, teacher, make_class):
    # Was broken: exam.examlisteningpassage_set didn't exist -> AttributeError,
    # so no exam could ever be deleted.
    classroom = make_class(teacher)
    exam = Exam.objects.create(classroom=classroom, name='M', exam_type='M')
    client.force_login(teacher.user)
    resp = client.post(reverse('institution:delete_exam', kwargs={'exam_id': exam.id}))
    assert resp.status_code == 302
    assert not Exam.objects.filter(id=exam.id).exists()


@pytest.mark.django_db
def test_delete_exam_with_listening_passage(client, teacher, make_class):
    from Institution.models import ExamListeningPassage
    classroom = make_class(teacher)
    exam = Exam.objects.create(classroom=classroom, name='M', exam_type='M')
    ExamListeningPassage.objects.create(exam=exam, audio_file='x.mp3')
    client.force_login(teacher.user)
    resp = client.post(reverse('institution:delete_exam', kwargs={'exam_id': exam.id}))
    assert resp.status_code == 302
    assert not Exam.objects.filter(id=exam.id).exists()


@pytest.mark.django_db
def test_delete_exam_blocked_when_results_exist(client, teacher, student, make_class):
    classroom = make_class(teacher)
    enr = Enrollment.objects.create(student=student, classroom=classroom)
    exam = Exam.objects.create(classroom=classroom, name='M', exam_type='M')
    ExamResult.objects.create(enrollment=enr, exam=exam)
    client.force_login(teacher.user)
    resp = client.post(reverse('institution:delete_exam', kwargs={'exam_id': exam.id}))
    assert resp.status_code == 302
    assert Exam.objects.filter(id=exam.id).exists()  # a student took it -> kept


@pytest.mark.django_db
def test_exam_visible_in_dashboard_during_window(client, teacher, student, make_class):
    classroom = make_class(teacher)
    Enrollment.objects.create(student=student, classroom=classroom)
    now = timezone.now()
    exam = Exam.objects.create(classroom=classroom, name='Mid', exam_type='M',
                               scheduled_date=now - datetime.timedelta(minutes=5),
                               duration_minutes=90)
    client.force_login(student.user)
    resp = client.get(reverse('institution:student_dashboard'))
    assert resp.status_code == 200
    assert resp.context['exam'] is not None
    assert resp.context['exam'].id == exam.id


@pytest.mark.django_db
def test_future_exam_not_visible_in_dashboard(client, teacher, student, make_class):
    classroom = make_class(teacher)
    Enrollment.objects.create(student=student, classroom=classroom)
    now = timezone.now()
    Exam.objects.create(classroom=classroom, name='Mid', exam_type='M',
                        scheduled_date=now + datetime.timedelta(hours=3),
                        duration_minutes=90)
    client.force_login(student.user)
    resp = client.get(reverse('institution:student_dashboard'))
    assert resp.status_code == 200
    assert resp.context['exam'] is None
