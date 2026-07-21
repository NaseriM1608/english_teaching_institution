from django.apps import AppConfig


class AccountsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'Accounts'
    # REQUIREMENT 2: plain-Persian nav label instead of the code name "Accounts".
    verbose_name = 'کاربران و ثبت‌نام'

    def ready(self):
        from . import checks  # noqa: F401  (registers system checks)
