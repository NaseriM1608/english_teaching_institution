import random
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse, Http404
from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login as dj_login, logout as dj_logout
from django.urls import reverse

from .models import User, Student, RequestTeaching
from .forms import StudentSignupForm, RequestTeachingForm
from django.contrib.auth.decorators import login_required
from kavenegar import *
from dotenv import load_dotenv
from openai import OpenAI
import os
from django.shortcuts import render
from django.http import HttpResponse, JsonResponse
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_http_methods
import random
import json

load_dotenv()
sms_api = KavenegarAPI(os.getenv('SMS_API_KEY'))

from django.shortcuts import render
from django.http import HttpResponse, JsonResponse
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_http_methods
import random
import json

# Store OTPs temporarily (use Redis or cache in production)
otp_storage = {}


@ensure_csrf_cookie
def login(request):
    return render(request, 'login.html')


@require_http_methods(["POST"])
def send_otp(request):
    """Send OTP to phone number"""
    try:
        data = json.loads(request.body)
        phone = data.get('phone')

        if not phone or len(phone) != 11:
            return JsonResponse({'error': 'شماره موبایل معتبر نیست'}, status=400)

        # Generate 5-digit OTP
        otp = random.randint(10000, 99999)

        # Store OTP (in production, use cache with expiration)
        otp_storage[phone] = str(otp)

        # Send SMS (your existing SMS API code)
        try:
            params = {
                'receptor': phone,
                'template': 'code',
                'token': str(otp),
                'type': 'sms',
            }
            response = sms_api.verify_lookup(params)
            print(f"OTP for {phone}: {otp}")  # For testing
        except Exception as e:
            print(f"SMS Error: {e}")

        return JsonResponse({'success': True, 'message': 'کد ارسال شد'})

    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)


@require_http_methods(["POST"])
def verify_otp(request):
    """Verify OTP and log in user"""
    try:
        data = json.loads(request.body)
        phone = data.get('phone')
        otp = data.get('otp')

        if not phone or not otp:
            return JsonResponse({'error': 'اطلاعات ناقص است'}, status=400)

        # Verify OTP
        stored_otp = otp_storage.get(phone)

        if stored_otp and stored_otp == otp:
            # Clear OTP after successful verification
            del otp_storage[phone]

            # Here you can create/get user and log them in
            user = User.objects.filter(username=phone).first()
            if not user:
                return JsonResponse({'error': 'کاربری با این مشخصات یافت نشد.'}, status=400)

            dj_login(request, user)

            if user.user_type == 'T':
                return JsonResponse({
                    'redirect': reverse('institution:teacher_dashboard')
                })
            return JsonResponse({
                'redirect': reverse('institution:student_dashboard')
            })
        else:
            return JsonResponse({'error': 'کد تایید اشتباه است'}, status=400)

    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)

def logout(request):
    user = request.user
    if user.is_authenticated:
        dj_logout(request)
        return redirect('login')
    else:
        return redirect('login')




# Store OTPs and signup data temporarily (use Redis or cache in production)
signup_storage = {}


@ensure_csrf_cookie
def sign_up(request):
    """Render the signup page"""
    return render(request, 'sign_up.html')


@require_http_methods(["POST"])
def send_signup_otp(request):
    """Send OTP for signup"""
    try:
        data = json.loads(request.body)
        first_name = data.get('firstName', '').strip()
        last_name = data.get('lastName', '').strip()
        phone = data.get('phone', '').strip()

        # Validation
        if not first_name or not last_name:
            return JsonResponse({'error': 'لطفا نام و نام خانوادگی را وارد کنید'}, status=400)

        if not phone or len(phone) != 11:
            return JsonResponse({'error': 'شماره موبایل معتبر نیست'}, status=400)

        # Check if phone already exists
        # if User.objects.filter(username=phone).exists():
        #     return JsonResponse({'error': 'این شماره قبلا ثبت‌نام کرده است'}, status=400)

        # Generate 5-digit OTP
        otp = random.randint(10000, 99999)

        # Store signup data temporarily
        signup_storage[phone] = {
            'otp': str(otp),
            'first_name': first_name,
            'last_name': last_name
        }

        # Send SMS (your existing SMS API code)
        try:
            params = {
                'receptor': phone,
                'template': 'code',
                'token': str(otp),
                'type': 'sms',
            }
            response = sms_api.verify_lookup(params)
            print(f"Signup OTP for {phone}: {otp}")  # For testing
            print(f"User: {first_name} {last_name}")
        except Exception as e:
            print(f"SMS Error: {e}")

        return JsonResponse({'success': True, 'message': 'کد تایید ارسال شد'})

    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)


@require_http_methods(["POST"])
def verify_signup_otp(request):
    """Verify OTP and complete signup"""
    try:
        data = json.loads(request.body)
        phone = data.get('phone')
        otp = data.get('otp')

        if not phone or not otp:
            return JsonResponse({'error': 'اطلاعات ناقص است'}, status=400)

        # Get stored signup data
        signup_data = signup_storage.get(phone)

        if not signup_data:
            return JsonResponse({'error': 'اطلاعات ثبت‌نام یافت نشد. لطفا دوباره تلاش کنید'}, status=400)

        # Verify OTP
        if signup_data['otp'] != otp:
            return JsonResponse({'error': 'کد تایید اشتباه است'}, status=400)

        # Create user (replace with your actual StudentSignupForm logic)
        try:
            # Example user creation:
            user = User.objects.create_user(
                username=phone,
                first_name=signup_data['first_name'],
                last_name=signup_data['last_name']
            )


            student = Student.objects.create(
                user=user
            )

            # Log the user in
            dj_login(request, user)

            # Clear signup data after successful registration
            del signup_storage[phone]

            return JsonResponse({
                'redirect': reverse('institution:home')
            })
        except Exception as e:
            return JsonResponse({'error': f'خطا در ثبت‌نام: {str(e)}'}, status=500)

    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)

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

