"""Test settings: fast, isolated, and DB-agnostic.

Runs against SQLite in-memory so the suite needs no SQL Server instance and is
CI-friendly. Only logic is exercised here — production still uses mssql.
"""
import os

# Ensure the lazy clients / startup checks see *some* value during tests.
os.environ.setdefault('SMS_API_KEY', 'test-sms-key')
os.environ.setdefault('OPENAI_API_KEY', 'test-openai-key')

from config.settings import *  # noqa: E402,F401,F403

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': ':memory:',
    }
}

CACHES = {
    'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'},
}

# Fast, insecure hashing — fine for tests only.
PASSWORD_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']

MEDIA_ROOT = os.path.join(BASE_DIR, 'test_media')  # noqa: F405
