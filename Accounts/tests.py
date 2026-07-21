import json

import pytest
from django.core.cache import cache
from django.urls import reverse

from Accounts import sms as sms_module
from Accounts.models import User, Student


def _json_post(client, url, payload):
    return client.post(url, data=json.dumps(payload), content_type='application/json')


# --------------------------- OTP login ---------------------------

@pytest.mark.django_db
def test_send_otp_valid_stores_code(client, mock_sms):
    cache.clear()
    resp = _json_post(client, reverse('accounts:send_otp'), {'phone': '09120000005'})
    assert resp.status_code == 200
    assert cache.get('otp:09120000005') is not None
    mock_sms.verify_lookup.assert_called_once()


@pytest.mark.django_db
def test_send_otp_invalid_phone(client, mock_sms):
    resp = _json_post(client, reverse('accounts:send_otp'), {'phone': '123'})
    assert resp.status_code == 400


@pytest.mark.django_db
def test_send_otp_throttled_on_second_call(client, mock_sms):
    cache.clear()
    url = reverse('accounts:send_otp')
    assert _json_post(client, url, {'phone': '09120000006'}).status_code == 200
    # C6: immediate re-send is within the cooldown window
    assert _json_post(client, url, {'phone': '09120000006'}).status_code == 429


@pytest.mark.django_db
def test_verify_otp_logs_in_student(client, make_user):
    cache.clear()
    make_user('09120000007', user_type='S')
    cache.set('otp:09120000007', '54321', 300)
    resp = _json_post(client, reverse('accounts:verify_otp'),
                      {'phone': '09120000007', 'otp': '54321'})
    assert resp.status_code == 200
    assert resp.json()['redirect'] == reverse('institution:student_dashboard')
    assert cache.get('otp:09120000007') is None  # cleared after use


@pytest.mark.django_db
def test_verify_otp_teacher_redirect(client, make_user):
    cache.clear()
    make_user('09110000007', user_type='T')
    cache.set('otp:09110000007', '11111', 300)
    resp = _json_post(client, reverse('accounts:verify_otp'),
                      {'phone': '09110000007', 'otp': '11111'})
    assert resp.json()['redirect'] == reverse('institution:teacher_classes')


@pytest.mark.django_db
def test_verify_otp_wrong_code(client, make_user):
    cache.clear()
    make_user('09120000008')
    cache.set('otp:09120000008', '00000', 300)
    resp = _json_post(client, reverse('accounts:verify_otp'),
                      {'phone': '09120000008', 'otp': '99999'})
    assert resp.status_code == 400


@pytest.mark.django_db
def test_verify_otp_unknown_user(client):
    cache.clear()
    cache.set('otp:09120000009', '22222', 300)
    resp = _json_post(client, reverse('accounts:verify_otp'),
                      {'phone': '09120000009', 'otp': '22222'})
    assert resp.status_code == 400


# --------------------------- OTP signup ---------------------------

@pytest.mark.django_db
def test_send_signup_otp_new_phone(client, mock_sms):
    cache.clear()
    resp = _json_post(client, reverse('accounts:send_signup_otp'),
                      {'firstName': 'Ali', 'lastName': 'Reza', 'phone': '09120000010'})
    assert resp.status_code == 200
    assert cache.get('signup:09120000010')['first_name'] == 'Ali'


@pytest.mark.django_db
def test_send_signup_otp_existing_phone(client, mock_sms, make_user):
    make_user('09120000011')
    resp = _json_post(client, reverse('accounts:send_signup_otp'),
                      {'firstName': 'A', 'lastName': 'B', 'phone': '09120000011'})
    assert resp.status_code == 400


@pytest.mark.django_db
def test_verify_signup_otp_creates_user_and_student(client):
    cache.clear()
    cache.set('signup:09120000012',
              {'otp': '33333', 'first_name': 'New', 'last_name': 'User'}, 600)
    resp = _json_post(client, reverse('accounts:verify_signup_otp'),
                      {'phone': '09120000012', 'otp': '33333'})
    assert resp.status_code == 200
    user = User.objects.get(username='09120000012')
    assert user.first_name == 'New'
    assert Student.objects.filter(user=user).exists()


# --------------------------- password login (H7) ---------------------------

@pytest.mark.django_db
def test_login_view_role_based_redirect(client, make_user):
    make_user('09120000013', user_type='S', password='secret12345')
    resp = _json_post(client, reverse('accounts:login_verify'),
                      {'phone': '09120000013', 'password': 'secret12345'})
    assert resp.status_code == 200
    assert resp.json()['redirect'] == reverse('institution:student_dashboard')


@pytest.mark.django_db
def test_login_view_bad_credentials(client, make_user):
    make_user('09120000014', password='rightpass123')
    resp = _json_post(client, reverse('accounts:login_verify'),
                      {'phone': '09120000014', 'password': 'wrongpass'})
    assert resp.status_code == 401


# --------------------------- lazy SMS client (M2) ---------------------------

def test_get_sms_client_requires_key(monkeypatch):
    monkeypatch.delenv('SMS_API_KEY', raising=False)
    sms_module._client = None
    with pytest.raises(RuntimeError):
        sms_module.get_sms_client()
    sms_module._client = None


# --------------------------- OTP brute-force lockout ---------------------------

@pytest.mark.django_db
def test_verify_otp_locks_after_max_attempts(client, make_user):
    cache.clear()
    make_user('09121114455')
    cache.set('otp:09121114455', '12345', 300)
    url = reverse('accounts:verify_otp')

    for _ in range(5):
        resp = _json_post(client, url, {'phone': '09121114455', 'otp': '00000'})
        assert resp.status_code == 400

    # 6th attempt is refused even with the RIGHT code, and the code is dead
    resp = _json_post(client, url, {'phone': '09121114455', 'otp': '12345'})
    assert resp.status_code == 429
    assert cache.get('otp:09121114455') is None


@pytest.mark.django_db
def test_send_otp_has_no_backdoor_phone(client, make_user, mock_sms):
    """Regression: POSTing a magic phone number must never log the caller in."""
    cache.clear()
    make_user('09364940895', user_type='T')
    resp = _json_post(client, reverse('accounts:send_otp'), {'phone': '09364940895'})
    assert resp.status_code == 200
    # still anonymous: sending a code is not authentication
    assert '_auth_user_id' not in client.session


# --------------------------- password-login lockout ---------------------------

@pytest.mark.django_db
def test_login_locks_after_repeated_failures(client, make_user):
    cache.clear()
    make_user('09121230000', password='rightpass12')
    url = reverse('accounts:login_verify')
    # 5 wrong attempts -> 401 each
    for _ in range(5):
        r = _json_post(client, url, {'phone': '09121230000', 'password': 'wrong'})
        assert r.status_code == 401
    # 6th attempt is locked out (429) even with the CORRECT password
    r = _json_post(client, url, {'phone': '09121230000', 'password': 'rightpass12'})
    assert r.status_code == 429
