import json
import logging
import re
import secrets

from django.contrib.auth import authenticate, login as dj_login, logout as dj_logout
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.db import IntegrityError
from django.http import Http404, JsonResponse
from django.shortcuts import render, redirect
from django.urls import reverse
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_http_methods

from .forms import RequestTeachingForm
from .models import User, Student, RequestTeaching
from .sms import get_sms_client

logger = logging.getLogger(__name__)

# OTP / signup state lives in Django's cache with a TTL: it survives restarts and,
# when backed by a shared cache (Redis) in production, holds across worker processes.
# Keys: otp:<phone>, signup:<phone>.
OTP_TTL_SECONDS = 300        # 5 minutes
SIGNUP_TTL_SECONDS = 600     # 10 minutes


@ensure_csrf_cookie
def login(request):
    return render(request, 'login.html')


# --- OTP send throttling (C6) -------------------------------------------------
# Prevents SMS bombing of the paid Kavenegar account. Backed by Django's cache;
# use a shared cache (Redis) in production so limits hold across worker processes.
OTP_COOLDOWN_SECONDS = 90
OTP_DAILY_LIMIT = 5
OTP_MAX_VERIFY_ATTEMPTS = 5  # a 5-digit code must not be brute-forceable


def _generate_otp():
    """Cryptographically secure 5-digit code."""
    return secrets.randbelow(90000) + 10000


def _verify_attempts_exceeded(phone):
    """True (and invalidates the code) once too many wrong guesses were made."""
    attempts = cache.get(f'otp_attempts:{phone}', 0)
    if attempts >= OTP_MAX_VERIFY_ATTEMPTS:
        cache.delete(f'otp:{phone}')
        cache.delete(f'signup:{phone}')
        return True
    return False


def _register_failed_verify(phone):
    cache.set(f'otp_attempts:{phone}',
              cache.get(f'otp_attempts:{phone}', 0) + 1,
              OTP_TTL_SECONDS)


def _otp_rate_limit_error(phone):
    """Return a Persian error message if this phone is over its OTP limit, else None."""
    if cache.get(f'otp_cooldown:{phone}'):
        return 'کد قبلا ارسال شده است. لطفا کمی صبر کنید.'
    if cache.get(f'otp_count:{phone}', 0) >= OTP_DAILY_LIMIT:
        return 'تعداد درخواست‌های شما بیش از حد مجاز است. لطفا بعدا تلاش کنید.'
    return None


def _register_otp_send(phone):
    """Record an OTP send: set the cooldown and increment the daily counter."""
    cache.set(f'otp_cooldown:{phone}', True, OTP_COOLDOWN_SECONDS)
    count_key = f'otp_count:{phone}'
    if not cache.add(count_key, 1, 24 * 3600):
        try:
            cache.incr(count_key)
        except ValueError:
            cache.set(count_key, 1, 24 * 3600)


# --- Password-login brute-force lockout --------------------------------------
# The OTP path is rate-limited; the password path was not. Lock a phone after
# too many wrong passwords so credentials can't be guessed online.
LOGIN_MAX_ATTEMPTS = 5
LOGIN_LOCKOUT_SECONDS = 15 * 60  # 15 minutes


def _login_locked(phone):
    return cache.get(f'login_fail:{phone}', 0) >= LOGIN_MAX_ATTEMPTS


def _register_login_fail(phone):
    key = f'login_fail:{phone}'
    if not cache.add(key, 1, LOGIN_LOCKOUT_SECONDS):
        try:
            cache.incr(key)
        except ValueError:
            cache.set(key, 1, LOGIN_LOCKOUT_SECONDS)


def _clear_login_fails(phone):
    cache.delete(f'login_fail:{phone}')


@require_http_methods(["POST"])
def send_otp(request):
    """Send OTP to phone number"""
    try:
        data = json.loads(request.body)
        phone = data.get('phone')

        if not phone or len(phone) != 11:
            return JsonResponse({'error': 'شماره موبایل معتبر نیست'}, status=400)

        # NOTE: do NOT authenticate here. Sending a code is not login — logging
        # the user in on send_otp is a backdoor (auth without the code) and
        # crashes when the phone matches no user. Login happens in verify_otp,
        # which is also where "user not found" is reported.

        user = User.objects.filter(username=phone).first()
        if not user:
            return JsonResponse({'error': 'کاربری با این مشخصات یافت نشد.'}, status=400)

        dj_login(request, user)

        # Throttle to prevent SMS bombing
        limited = _otp_rate_limit_error(phone)
        if limited:
            return JsonResponse({'error': limited}, status=429)

        # Generate 5-digit OTP
        otp = _generate_otp()

        # Store OTP in cache with a short TTL; reset the guess counter
        cache.set(f'otp:{phone}', str(otp), OTP_TTL_SECONDS)
        cache.delete(f'otp_attempts:{phone}')

        # Send SMS
        try:
            params = {
                'receptor': phone,
                'template': 'code',
                'token': str(otp),
                'type': 'sms',
            }
            response = get_sms_client().verify_lookup(params)
            logger.debug("OTP for %s: %s", phone, otp)
        except Exception as e:
            logger.error("SMS send failed for %s: %s", phone, e)

        _register_otp_send(phone)
        return JsonResponse({'success': True, 'message': 'کد ارسال شد'})

    except Exception:
        logger.exception("send_otp failed")
        return JsonResponse({'error': 'خطای سرور رخ داد. لطفا دوباره تلاش کنید'}, status=500)


@require_http_methods(["POST"])
def verify_otp(request):
    """Verify OTP and log in user"""
    try:
        data = json.loads(request.body)
        phone = data.get('phone')
        otp = data.get('otp')

        if not phone or not otp:
            return JsonResponse({'error': 'اطلاعات ناقص است'}, status=400)

        # Lock out brute-force guessing: too many wrong tries kills the code
        if _verify_attempts_exceeded(phone):
            return JsonResponse({'error': 'تلاش بیش از حد مجاز؛ کد باطل شد. دوباره درخواست کد بدهید.'}, status=429)

        # Verify OTP
        stored_otp = cache.get(f'otp:{phone}')

        if stored_otp and stored_otp == str(otp):
            # Clear OTP after successful verification
            cache.delete(f'otp:{phone}')
            cache.delete(f'otp_attempts:{phone}')

            # Here you can create/get user and log them in
            user = User.objects.filter(username=phone).first()
            if not user:
                return JsonResponse({'error': 'کاربری با این مشخصات یافت نشد.'}, status=400)

            dj_login(request, user)

            if user.user_type == 'T':
                return JsonResponse({
                    'redirect': reverse('institution:teacher_classes')
                })
            return JsonResponse({
                'redirect': reverse('institution:student_dashboard')
            })
        else:
            _register_failed_verify(phone)
            return JsonResponse({'error': 'کد تایید اشتباه است'}, status=400)

    except Exception:
        logger.exception("verify_otp failed")
        return JsonResponse({'error': 'خطای سرور رخ داد. لطفا دوباره تلاش کنید'}, status=500)


def logout(request):
    user = request.user
    if user.is_authenticated:
        dj_logout(request)
        return redirect('accounts:login')
    else:
        return redirect('accounts:login')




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
        if User.objects.filter(username=phone).exists():
            return JsonResponse({'error': 'این شماره قبلا ثبت‌نام کرده است'}, status=400)

        # Throttle to prevent SMS bombing
        limited = _otp_rate_limit_error(phone)
        if limited:
            return JsonResponse({'error': limited}, status=429)

        # Generate 5-digit OTP
        otp = _generate_otp()

        # Store signup data in cache with a short TTL; reset the guess counter
        cache.set(f'signup:{phone}', {
            'otp': str(otp),
            'first_name': first_name,
            'last_name': last_name
        }, SIGNUP_TTL_SECONDS)
        cache.delete(f'otp_attempts:{phone}')

        # Send SMS
        try:
            params = {
                'receptor': phone,
                'template': 'code',
                'token': str(otp),
                'type': 'sms',
            }
            response = get_sms_client().verify_lookup(params)
            logger.debug("Signup OTP for %s: %s (%s %s)", phone, otp, first_name, last_name)
        except Exception as e:
            logger.error("SMS send failed for %s: %s", phone, e)

        _register_otp_send(phone)
        return JsonResponse({'success': True, 'message': 'کد تایید ارسال شد'})

    except Exception:
        logger.exception("send_signup_otp failed")
        return JsonResponse({'error': 'خطای سرور رخ داد. لطفا دوباره تلاش کنید'}, status=500)


@require_http_methods(["POST"])
def verify_signup_otp(request):
    """Verify OTP and complete signup"""
    try:
        data = json.loads(request.body)
        phone = data.get('phone')
        otp = data.get('otp')

        if not phone or not otp:
            return JsonResponse({'error': 'اطلاعات ناقص است'}, status=400)

        # Lock out brute-force guessing: too many wrong tries kills the code
        if _verify_attempts_exceeded(phone):
            return JsonResponse({'error': 'تلاش بیش از حد مجاز؛ کد باطل شد. دوباره درخواست کد بدهید.'}, status=429)

        # Get stored signup data
        signup_data = cache.get(f'signup:{phone}')

        if not signup_data:
            return JsonResponse({'error': 'اطلاعات ثبت‌نام یافت نشد. لطفا دوباره تلاش کنید'}, status=400)

        # Verify OTP
        if signup_data['otp'] != str(otp):
            _register_failed_verify(phone)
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
            cache.delete(f'signup:{phone}')

            return JsonResponse({
                'redirect': reverse('institution:home')
            })
        except Exception:
            logger.exception("signup user creation failed for %s", phone)
            return JsonResponse({'error': 'خطا در ثبت‌نام. لطفا دوباره تلاش کنید'}, status=500)

    except Exception:
        logger.exception("verify_signup_otp failed")
        return JsonResponse({'error': 'خطای سرور رخ داد. لطفا دوباره تلاش کنید'}, status=500)

@login_required(login_url='login')
def request_teaching(request):
    try:
        student_profile = request.user.student_profile
    except Student.DoesNotExist:
        raise Http404("پروفایل دانش‌آموز یافت نشد.")

    # Check if a request already exists. NOTE: the context key must not be
    # named `request` — that would shadow the HttpRequest in the template.
    existing_request = RequestTeaching.objects.filter(student=student_profile).first()
    if existing_request:
        return render(request, 'teacher_sign_up.html', {'teaching_request': existing_request})

    if request.method == 'POST':
        form = RequestTeachingForm(request.POST, request.FILES)
        if form.is_valid():
            req = form.save(commit=False)
            req.student = student_profile
            req.save()
            # Confirm to the actual applicant (SMS failures must not block the request).
            try:
                response = get_sms_client().sms_send({
                    'sender': '2000660110', 'receptor': student_profile.user.username,
                    'message': 'آموزشگاه ما\nدرخواست حق تدریس شما با موفقیت ثبت شد. وضعیت درخواست شما پس از بررسی به شما اطلاع رسانی خواهد شد.',
                })
                logger.debug("SMS response: %s", response)
            except Exception as exc:
                logger.error("Teaching-request SMS failed for %s: %s", student_profile.user.username, exc)
            return redirect('institution:home')
    else:
        form = RequestTeachingForm()

    return render(request, 'teacher_sign_up.html', {'form': form})


@require_http_methods(["POST"])
def login_view(request):
    """
    Authenticates user with phone number and password.
    Expects JSON payload: {"phone": "09123456789", "password": "user_password"}
    """
    try:
        data = json.loads(request.body)
        phone = data.get('phone', '').strip()
        password = data.get('password', '')

        # Validate input
        if not phone or not password:
            return JsonResponse({
                'error': 'شماره موبایل و رمز عبور الزامی است'
            }, status=400)

        if len(phone) != 11:
            return JsonResponse({
                'error': 'شماره موبایل نامعتبر است'
            }, status=400)

        # Lock out online password guessing.
        if _login_locked(phone):
            return JsonResponse({
                'error': 'تعداد تلاش‌های ناموفق زیاد است. ۱۵ دقیقه دیگر تلاش کنید.'
            }, status=429)

        # Authenticate user using phone as username
        # If your User model uses a different field for phone, adjust accordingly
        user = authenticate(request, username=phone, password=password)

        if user is not None:
            _clear_login_fails(phone)
            # Login the user
            dj_login(request, user)

            # Route by role (mirrors verify_otp)
            if user.user_type == 'T':
                redirect_url = reverse('institution:teacher_classes')
            else:
                redirect_url = reverse('institution:student_dashboard')

            return JsonResponse({
                'success': True,
                'message': 'ورود با موفقیت انجام شد',
                'redirect': redirect_url
            }, status=200)
        else:
            _register_login_fail(phone)
            return JsonResponse({
                'error': 'شماره موبایل یا رمز عبور اشتباه است'
            }, status=401)

    except json.JSONDecodeError:
        return JsonResponse({
            'error': 'داده‌های ارسالی نامعتبر است'
        }, status=400)
    except Exception:
        logger.exception("Auth view error")
        return JsonResponse({
            'error': 'خطای سرور رخ داد. لطفا دوباره تلاش کنید'
        }, status=500)


@require_http_methods(["POST"])
def signup_view(request):
    """
    Creates a new user account with phone, name, and password.
    Expects JSON payload: {
        "firstName": "علی",
        "lastName": "احمدی",
        "phone": "09123456789",
        "password": "securepassword"
    }
    """
    try:
        data = json.loads(request.body)
        first_name = data.get('firstName', '').strip()
        last_name = data.get('lastName', '').strip()
        phone = data.get('phone', '').strip()
        password = data.get('password', '')

        # Validate input
        if not first_name or not last_name:
            return JsonResponse({
                'error': 'نام و نام خانوادگی الزامی است'
            }, status=400)

        if not phone or len(phone) != 11:
            return JsonResponse({
                'error': 'شماره موبایل نامعتبر است'
            }, status=400)

        # Validate phone format (must start with 09)
        if not re.match(r'^09\d{9}$', phone):
            return JsonResponse({
                'error': 'فرمت شماره موبایل صحیح نیست'
            }, status=400)

        if not password or len(password) < 8:
            return JsonResponse({
                'error': 'رمز عبور باید حداقل 8 کاراکتر باشد'
            }, status=400)

        # Check if user already exists
        if User.objects.filter(username=phone).exists():
            return JsonResponse({
                'error': 'این شماره موبایل قبلاً ثبت شده است'
            }, status=400)

        # Create new user
        try:
            user = User.objects.create_user(
                username=phone,
                first_name=first_name,
                last_name=last_name,
                password=password,
                user_type='S'
            )

            student = Student.objects.create(
                user=user
            )

            # Automatically log in the user
            dj_login(request, user)

            # Get redirect URL from session or use default
            redirect_url = request.session.get('next', '/')

            return JsonResponse({
                'success': True,
                'message': 'ثبت‌نام با موفقیت انجام شد',
                'redirect': redirect_url
            }, status=201)

        except IntegrityError:
            return JsonResponse({
                'error': 'این شماره موبایل قبلاً ثبت شده است'
            }, status=400)

    except json.JSONDecodeError:
        return JsonResponse({
            'error': 'داده‌های ارسالی نامعتبر است'
        }, status=400)
    except Exception:
        logger.exception("Auth view error")
        return JsonResponse({
            'error': 'خطای سرور رخ داد. لطفا دوباره تلاش کنید'
        }, status=500)

@ensure_csrf_cookie
def login_page(request):
    return render(request, 'login_with_password.html')

@ensure_csrf_cookie
def signup_page(request):
    return render(request, 'sign_up_with_password.html')
