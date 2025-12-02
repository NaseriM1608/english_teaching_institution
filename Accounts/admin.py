from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.forms import UserCreationForm
from .models import Teacher, Student, User


# Register your models here.

class StudentInline(admin.StackedInline):
    model = Student
    can_delete = False
    extra = 0


class TeacherInline(admin.StackedInline):
    model = Teacher
    can_delete = False
    extra = 0


class CustomUserCreationForm(UserCreationForm):
    class Meta:
        model = User
        fields = ('username', 'email', 'user_type')


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    add_form = CustomUserCreationForm

    # Add fieldsets for creating new users
    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('username', 'email', 'user_type', 'password1', 'password2'),
        }),
    )

    def get_inline_instances(self, request, obj=None):
        """Show only the relevant inline based on user_type."""
        if not obj:
            # creating a new user → no inlines
            return []

        inlines = []
        if obj.user_type == 'S':
            inlines.append(StudentInline(self.model, self.admin_site))
        elif obj.user_type == 'T':
            inlines.append(TeacherInline(self.model, self.admin_site))

        return inlines

    def save_model(self, request, obj, form, change):
        """Automatically create the Student or Teacher profile when creating a new user."""
        is_new = obj.pk is None
        super().save_model(request, obj, form, change)

        if is_new:
            if obj.user_type == 'S' and not hasattr(obj, 'student_profile'):
                Student.objects.create(user=obj)
            elif obj.user_type == 'T' and not hasattr(obj, 'teacher_profile'):
                Teacher.objects.create(user=obj)


@admin.register(Teacher)
class TeacherAdmin(admin.ModelAdmin):
    list_display = [
        'first_name',
        'last_name',
        'email',
        'date_joined',
        'hourly_rate',
    ]
    list_filter = ['hourly_rate', 'user__date_joined']
    search_fields = ['user__first_name', 'user__last_name']

    def first_name(self, obj):
        return obj.user.first_name

    first_name.short_description = 'First Name'

    def last_name(self, obj):
        return obj.user.last_name

    last_name.short_description = 'Last Name'

    def email(self, obj):
        return obj.user.email

    email.short_description = 'Email'

    def date_joined(self, obj):
        return obj.user.date_joined

    date_joined.short_description = 'Date Joined'


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ['first_name', 'last_name', 'email', 'current_level', 'classroom', 'partner_name']
    list_filter = ['current_level', 'user__date_joined']
    search_fields = ['user__first_name', 'user__last_name', 'classroom__room']

    def first_name(self, obj):
        return obj.user.first_name

    first_name.short_description = 'First Name'

    def last_name(self, obj):
        return obj.user.last_name

    last_name.short_description = 'Last Name'

    def email(self, obj):
        return obj.user.email

    email.short_description = 'Email'

    def date_joined(self, obj):
        return obj.user.date_joined

    date_joined.short_description = 'Date Joined'

    def partner_name(self, obj):
        if not obj.partner:
            return "—"
        return f"{obj.partner.user.first_name} {obj.partner.user.last_name}"

    partner_name.short_description = 'Partner'