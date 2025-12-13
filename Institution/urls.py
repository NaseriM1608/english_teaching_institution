from django.urls import path
from Institution.views import *

urlpatterns = [
    path('mc_problems/', display_mc_problems, name='display_mc_problems'),
    path('submit_mc/<int:test_result_id>/', submit_mc_answers, name='submit_mc_answers'),
    path('writing_problem/<int:test_result_id>/', display_writing_problems, name='display_writing_problems'),
    path('submit_writing/<int:test_result_id>/', submit_writing_answer, name='submit_writing_answer'),
    path('reading_problems/<int:test_result_id>/', display_reading_problems, name='display_reading_problems'),
    path('submit_reading_answers/<int:test_result_id>/', submit_reading_answers, name='submit_reading_answers'),
    path('student/dashboard/', student_dashboard, name='student_dashboard'),
    path('teacher/dashboard/', teacher_dashboard, name='teacher_dashboard'),
    path('teacher/update_student_scores/', update_student_score, name='update_student_score'),
    path('teacher/take_attendance/', take_attendance, name='take_attendance'),
    path('student/partner_up/', partner_up, name = 'partner_up'),
    path('student/partnership_dashboard', partnership_dashboard, name = 'partnership_dashboard')
]
