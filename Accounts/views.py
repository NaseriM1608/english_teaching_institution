from django.core.exceptions import PermissionDenied
from django.http import HttpResponse, Http404
from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login as dj_login, logout as dj_logout
from .models import User, Student, RequestTeaching
from .forms import StudentSignupForm, RequestTeachingForm
from django.contrib.auth.decorators import login_required


# Create your views here.

def login(request):
    if request.method == "POST":
        username = request.POST['username']
        password = request.POST['password']
        user = authenticate(request, username=username, password=password)
        if user is not None:
            dj_login(request, user)
            if user.is_staff:
                return redirect('admin')
            if user.user_type =='S' and user.is_active:
                return HttpResponse('logged in')
            if user.user_type == 'T' and user.is_active:
                return HttpResponse('institution:teacher_dashboard')
        else:
            return render(request, 'login.html', {'error': 'نام کاربری با رمز عبور اشتباه است.'})

    return render(request, 'login.html')


def logout(request):
    user = request.user
    if user.is_authenticated:
        dj_logout(request)
        return redirect('login')
    else:
        return redirect('login')


def sign_up_student(request):
    if request.method == "POST":
        form = StudentSignupForm(request.POST)
        if form.is_valid():
            student = form.save()
            return HttpResponse(str(student))
    else:
        form = StudentSignupForm()

    return render(request, 'sign_up.html', {'form': form})


@login_required(login_url='login')
def request_teaching(request):
    try:
        student_profile = request.user.student_profile
    except Student.DoesNotExist:
        return Http404

    # Check if a request already exists
    existing_request = RequestTeaching.objects.filter(student=student_profile).first()
    if existing_request:
        return render(request, 'request_teaching/status.html', {'request': existing_request})

    if request.method == 'POST':
        form = RequestTeachingForm(request.POST, request.FILES)
        if form.is_valid():
            req = form.save(commit=False)
            req.student = student_profile
            req.save()
            return HttpResponse('request_teaching_status')  # Redirect to a page showing the request status
    else:
        form = RequestTeachingForm()

    return render(request, 'teacher_sign_up.html', {'form': form})

