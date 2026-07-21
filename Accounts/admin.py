from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.forms import UserCreationForm
from django.utils.html import format_html

from Institution import admin_display as dd
from Institution.admin_support import GuidedAdmin
from .models import Teacher, Student, User, RequestTeaching, approve_student_as_teacher, reject_student_as_teacher


class StudentInline(admin.StackedInline):
    model = Student
    can_delete = False
    extra = 0
    verbose_name = 'پرونده دانش‌آموز'
    verbose_name_plural = 'پرونده دانش‌آموز'


class TeacherInline(admin.StackedInline):
    model = Teacher
    can_delete = False
    extra = 0
    search_fields = ['user__first_name', 'user__last_name']
    verbose_name = 'پرونده مدرس'
    verbose_name_plural = 'پرونده مدرس'


class CustomUserCreationForm(UserCreationForm):
    class Meta:
        model = User
        fields = ('username', 'first_name', 'last_name', 'email', 'user_type')


@admin.register(User)
class CustomUserAdmin(GuidedAdmin, UserAdmin):
    page_help = 'همه کاربران سامانه (دانش‌آموزان و مدرس‌ها). برای افزودن کاربر جدید از دکمه بالا استفاده کنید.'
    form_help = 'شماره موبایل نام ورود کاربر است. نوع کاربر (دانش‌آموز یا مدرس) را درست انتخاب کنید.'
    delete_warning = 'این کاربر و همه اطلاعات مرتبط با او (پرونده، ثبت‌نام‌ها، نمرات و ...) برای همیشه حذف می‌شود.'

    add_form = CustomUserCreationForm

    list_display = ['username', 'first_name', 'last_name', 'user_type_display', 'active_badge']
    list_filter = ['user_type', 'is_active']
    search_fields = ['username', 'first_name', 'last_name']
    ordering = ['username']

    # Persian, non-technical section titles for the edit form.
    fieldsets = (
        ('حساب کاربری', {'fields': ('username', 'password')}),
        ('اطلاعات شخصی', {'fields': ('first_name', 'last_name', 'email', 'user_type')}),
        ('دسترسی‌ها', {
            'fields': ('is_active', 'is_staff', 'is_superuser', 'groups', 'user_permissions'),
            'classes': ('collapse',),
        }),
        ('تاریخ‌های مهم', {'fields': ('last_login', 'date_joined'), 'classes': ('collapse',)}),
    )

    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('username', 'first_name', 'last_name', 'email', 'user_type', 'password1', 'password2'),
        }),
    )

    def user_type_display(self, obj):
        if obj.user_type == 'T':
            return dd.pill('مدرس', dd.PRIMARY, dd.WHITE)
        return dd.pill('دانش‌آموز', dd.SUCCESS, dd.WHITE)

    user_type_display.short_description = 'نوع کاربر'
    user_type_display.admin_order_field = 'user_type'

    def active_badge(self, obj):
        return dd.yes_no(obj.is_active, 'فعال', 'غیرفعال')

    active_badge.short_description = 'وضعیت'
    active_badge.admin_order_field = 'is_active'

    def get_inline_instances(self, request, obj=None):
        """Show only the relevant profile card based on the user's type."""
        if not obj:
            return []
        if obj.user_type == 'S':
            return [StudentInline(self.model, self.admin_site)]
        elif obj.user_type == 'T':
            return [TeacherInline(self.model, self.admin_site)]
        return []

    def save_model(self, request, obj, form, change):
        """Automatically create the matching profile when creating a new user."""
        is_new = obj.pk is None
        super().save_model(request, obj, form, change)
        if is_new:
            if obj.user_type == 'S' and not hasattr(obj, 'student_profile'):
                Student.objects.create(user=obj)
            elif obj.user_type == 'T' and not hasattr(obj, 'teacher_profile'):
                Teacher.objects.create(user=obj)


@admin.register(Teacher)
class TeacherAdmin(GuidedAdmin):
    page_help = 'فهرست مدرس‌های آموزشگاه، دستمزد ساعتی و اطلاعات تماس آن‌ها.'
    delete_warning = 'پرونده این مدرس حذف می‌شود. (برای حذف کامل کاربر، از صفحه «همه کاربران» اقدام کنید.)'
    list_display = ['first_name', 'last_name', 'email', 'joined_j', 'rate_display']
    list_filter = ['hourly_rate', 'user__date_joined']
    search_fields = ['user__first_name', 'user__last_name']

    def first_name(self, obj):
        return obj.user.first_name

    first_name.short_description = 'نام'

    def last_name(self, obj):
        return obj.user.last_name

    last_name.short_description = 'نام خانوادگی'

    def email(self, obj):
        return obj.user.email or dd.muted('—')

    email.short_description = 'ایمیل'

    def joined_j(self, obj):
        return dd.jdate(obj.user.date_joined)

    joined_j.short_description = 'تاریخ عضویت'
    joined_j.admin_order_field = 'user__date_joined'

    def rate_display(self, obj):
        return format_html('{} تومان', dd.fa_digits(f'{obj.hourly_rate:,.0f}'))

    rate_display.short_description = 'دستمزد ساعتی'
    rate_display.admin_order_field = 'hourly_rate'


@admin.register(Student)
class StudentAdmin(GuidedAdmin):
    page_help = 'فهرست دانش‌آموزان و سطح فعلی آن‌ها (سطح پس از آزمون تعیین سطح مشخص می‌شود).'
    delete_warning = 'پرونده این دانش‌آموز حذف می‌شود. (برای حذف کامل کاربر، از صفحه «همه کاربران» اقدام کنید.)'
    list_display = ['first_name', 'last_name', 'email', 'level_display']
    list_filter = ['current_level', 'user__date_joined']
    search_fields = ['user__first_name', 'user__last_name']

    def first_name(self, obj):
        return obj.user.first_name

    first_name.short_description = 'نام'

    def last_name(self, obj):
        return obj.user.last_name

    last_name.short_description = 'نام خانوادگی'

    def email(self, obj):
        return obj.user.email or dd.muted('—')

    email.short_description = 'ایمیل'

    def level_display(self, obj):
        return dd.level_badge(obj.current_level)

    level_display.short_description = 'سطح فعلی'
    level_display.admin_order_field = 'current_level'


@admin.register(RequestTeaching)
class RequestTeachingAdmin(GuidedAdmin):
    page_help = ('درخواست‌های دانش‌آموزانی که می‌خواهند مدرس شوند. با تغییر وضعیت به «تأیید شده»، '
                 'پرونده مدرس برای آن‌ها ساخته و پیامک اطلاع‌رسانی می‌شود.')
    delete_warning = 'این درخواست تدریس حذف می‌شود.'
    list_display = ['student', 'status_badge', 'request_j']
    list_filter = ['status', 'request_date']
    readonly_fields = ['request_date']

    def status_badge(self, obj):
        styles = {'A': (dd.SUCCESS, dd.WHITE), 'P': (dd.ACCENT, dd.ACCENT_INK), 'R': (dd.DANGER, dd.WHITE)}
        bg, fg = styles.get(obj.status, (dd.SURFACE_2, dd.MUTED))
        return dd.pill(obj.get_status_display(), bg, fg)

    status_badge.short_description = 'وضعیت'
    status_badge.admin_order_field = 'status'

    def request_j(self, obj):
        return dd.jdatetime_full(obj.request_date)

    request_j.short_description = 'تاریخ درخواست'
    request_j.admin_order_field = 'request_date'

    def save_model(self, request, obj, form, change):
        previous_status = None
        if obj.pk:
            previous_status = (
                RequestTeaching.objects
                .filter(pk=obj.pk)
                .values_list('status', flat=True)
                .first()
            )

        super().save_model(request, obj, form, change)

        if obj.status == 'A' and previous_status != 'A':
            approve_student_as_teacher(obj)
        elif obj.status == 'R' and previous_status != 'R':
            reject_student_as_teacher(obj)
