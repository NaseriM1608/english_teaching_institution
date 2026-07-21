"""Throwaway settings to preview the admin UI against a local SQLite file
(no SQL Server needed). NOT for production — scratch/demo only."""
import os

os.environ.setdefault('SMS_API_KEY', 'preview')
os.environ.setdefault('OPENAI_API_KEY', 'preview')

from config.settings import *  # noqa

DEBUG = True
ALLOWED_HOSTS = ['*']

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': os.path.join(BASE_DIR, 'preview_admin.sqlite3'),  # noqa
    }
}
CACHES = {'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}}
PASSWORD_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']
