from django.apps import AppConfig


class InstitutionConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'Institution'
    # REQUIREMENT 2: plain-Persian nav label instead of the code name "Institution".
    verbose_name = 'مدیریت کلاس‌ها و آزمون‌ها'
