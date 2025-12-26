from django.urls import path, include
from Accounts.views import *

app_name = 'accounts'
urlpatterns = [
    path('sign_up/', sign_up, name='sign_up_student'),
    path('login/', login, name='login'),
    path('request_teaching/', request_teaching, name='request_teaching'),
    path('logout/', logout, name='logout'),
    path('login/send-otp/', send_otp, name='send_otp'),
    path('login/verify-otp/', verify_otp, name='verify_otp'),
    path('sign_up/send-signup-otp/', send_signup_otp, name='send_signup_otp'),
    path('sign_up/verify-signup-otp/', verify_signup_otp, name='verify_signup_otp'),
    path('institution/', include('Institution.urls')),

]
