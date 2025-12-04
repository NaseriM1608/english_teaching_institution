from django.urls import path
from Accounts.views import *


urlpatterns = [
    path('student/sign_up/', sign_up_student, name='sign_up_student'),
    path('student/dashboard/', student_dashboard, name='student_dashboard'),
    path('login/', login, name='login'),
    path('teacher/sign_up/', sign_up_teacher, name='sign_up_teacher'),
]
