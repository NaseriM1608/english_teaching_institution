from django.urls import path
from Accounts.views import *


urlpatterns = [
    path('sign_up/', sign_up_student, name='sign_up_student'),
    path('login/', login, name='login'),
    path('request_teaching/', request_teaching, name='request_teaching'),
    path('logout/', logout, name='logout')
]
