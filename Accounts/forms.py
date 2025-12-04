from django.core.validators import RegexValidator

from .models import Teacher, Student, User
from django import forms

phone_regex = RegexValidator(
    regex=r'^09[0-9]{9}$',
    message='شماره نامعتبر است.',
    code='invalid_format'
)

class TeacherForm(forms.ModelForm):
    # Include related User fields manually
    first_name = forms.CharField(max_length=150)
    last_name = forms.CharField(max_length=150)
    username = forms.CharField(max_length=11, validators=[phone_regex])
    email = forms.EmailField()

    class Meta:
        model = Teacher
        fields = ['resume']  # Teacher-specific fields

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        user = getattr(self.instance, "user", None)
        if user:
            self.fields['first_name'].initial = user.first_name
            self.fields['last_name'].initial = user.last_name
            self.fields['username'].initial = user.username
            self.fields['email'].initial = user.email


    def save(self, commit=True):
        teacher = super().save(commit=False)
        # Save User fields
        user = teacher.user
        user.first_name = self.cleaned_data['first_name']
        user.last_name = self.cleaned_data['last_name']
        user.username = self.cleaned_data['username']
        user.email = self.cleaned_data['email']
        if commit:
            user.save()
            teacher.save()
        return teacher


class StudentSignupForm(forms.ModelForm):
    first_name = forms.CharField(max_length=150, label='نام')
    last_name = forms.CharField(max_length=150, label='نام خانوادگی')
    username = forms.CharField(
        max_length=11,
        validators=[phone_regex],
        label='شماره موبایل'
    )
    password = forms.CharField(
        widget=forms.PasswordInput(),
        label='رمز عبور'
    )
    password_confirm = forms.CharField(
        widget=forms.PasswordInput(),
        label='تکرار رمز عبور'
    )

    class Meta:
        model = Student
        fields = []

    def clean_username(self):
        username = self.cleaned_data.get('username')
        if User.objects.filter(username=username).exists():
            raise forms.ValidationError('نام کاربری ثبت نام شده است.')
        return username

    def clean(self):
        cleaned_data = super().clean()
        password = cleaned_data.get('password')
        password_confirm = cleaned_data.get('password_confirm')

        if password and password_confirm and password != password_confirm:
            raise forms.ValidationError('رمزهای عبور مطابقت ندارند')

        return cleaned_data

    def save(self, commit=True):
        student = super().save(commit=False)

        # Create the User
        user = User.objects.create_user(
            username=self.cleaned_data['username'],
            password=self.cleaned_data['password'],
            first_name=self.cleaned_data['first_name'],
            last_name=self.cleaned_data['last_name'],
            user_type='S'
        )

        student.user = user

        if commit:
            student.save()

        return student