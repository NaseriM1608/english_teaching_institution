from django.core.validators import RegexValidator

from .models import Teacher, Student, User
from django import forms

phone_regex = RegexValidator(
    regex=r'^09[0-9]{9}$',
    message='شماره نامعتبر است.',
    code='invalid_format'
)

from django import forms
from .models import RequestTeaching

class RequestTeachingForm(forms.ModelForm):
    class Meta:
        model = RequestTeaching
        fields = ['resume']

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