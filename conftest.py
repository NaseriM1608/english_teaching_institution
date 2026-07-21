"""Shared pytest fixtures and lightweight model factories."""
import datetime
from unittest.mock import MagicMock

import pytest

from Accounts.models import User, Teacher, Student
from Institution.models import Class


@pytest.fixture
def make_user(db):
    def _make(username, user_type='S', password='pass12345', **extra):
        return User.objects.create_user(
            username=username, password=password, user_type=user_type, **extra
        )
    return _make


@pytest.fixture
def teacher(make_user):
    user = make_user('09110000001', user_type='T', first_name='Teach', last_name='Er')
    return Teacher.objects.create(user=user)


@pytest.fixture
def student(make_user):
    user = make_user('09120000001', user_type='S', first_name='Stu', last_name='Dent')
    return Student.objects.create(user=user, current_level='B1', sub_level=1)


@pytest.fixture
def make_class(db):
    def _make(teacher, **kw):
        defaults = dict(
            name='Class-1',
            start_date=datetime.date(2026, 1, 1),
            end_date=datetime.date(2026, 6, 1),
            exam_date=datetime.date(2026, 5, 1),
            capacity=2,
            level='B1',
            sub_level=1,
            days=['saturday'],
            time=datetime.time(10, 0),
        )
        defaults.update(kw)
        return Class.objects.create(teacher=teacher, **defaults)
    return _make


@pytest.fixture
def mock_sms(monkeypatch):
    """Patch the lazy SMS client so auth tests never hit the network."""
    client = MagicMock()
    monkeypatch.setattr('Accounts.views.get_sms_client', lambda: client)
    return client
