from django.core.exceptions import PermissionDenied
from django.http import HttpResponse
from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login as dj_login, logout as dj_logout
from .models import User
from .forms import TeacherForm, StudentSignupForm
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
            if user.user_type =='S':
                return HttpResponse('logged in')
            return redirect('teacher_dashboard')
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
def sign_up_teacher(request):
    user = request.user
    if request.method == "POST":
        form = TeacherForm(request.POST, request.FILES)
        if form.is_valid():
            form.instance.user = request.user
            form.save()
            return HttpResponse('teacher_success')
        else:
            return render(request, 'teacher_sign_up.html', {'form': form})
    else:
        form = TeacherForm()
        return render(request, 'teacher_sign_up.html', {'form': form, 'user': user})


@login_required(login_url='login')
def student_dashboard(request):
    user = request.user
    if user.user_type != 'S':
        raise PermissionDenied('Permission Denied')
    return render(request, 'student_dashboard.html')


@login_required(login_url='login')
def teacher_dashboard(request):
    user = request.user
    if user.user_type != 'T':
        raise PermissionDenied('Permission Denied')
    return render(request, 'teacher_dashboard.html')


