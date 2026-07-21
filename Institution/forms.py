from django import forms
from .models import RequestPartner


class RequestPartnerForm(forms.ModelForm):
    class Meta:
        model = RequestPartner
        fields = ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday', 'start_time',
                  'end_time']

        widgets = {
            'monday': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'tuesday': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'wednesday': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'thursday': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'friday': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'saturday': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'sunday': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'start_time': forms.TimeInput(attrs={
                'type': 'time',
                'class': 'form-control'
            }),
            'end_time': forms.TimeInput(attrs={
                'type': 'time',
                'class': 'form-control'
            }),
        }

        labels = {
            'monday': 'Monday',
            'tuesday': 'Tuesday',
            'wednesday': 'Wednesday',
            'thursday': 'Thursday',
            'friday': 'Friday',
            'saturday': 'Saturday',
            'sunday': 'Sunday',
            'start_time': 'Available From',
            'end_time': 'Available Until',
        }

        help_texts = {
            'start_time': 'What time are you available? (e.g., 18:00)',
            'end_time': 'Until what time? (e.g., 20:00)',
        }

    def clean(self):
        cleaned_data = super().clean()

        # Check if at least one day is selected
        days = [
            cleaned_data.get('monday'),
            cleaned_data.get('tuesday'),
            cleaned_data.get('wednesday'),
            cleaned_data.get('thursday'),
            cleaned_data.get('friday'),
            cleaned_data.get('saturday'),
            cleaned_data.get('sunday'),
        ]

        if not any(days):
            raise forms.ValidationError('Please select at least one day.')

        # Check if end time is after start time
        start_time = cleaned_data.get('start_time')
        end_time = cleaned_data.get('end_time')

        if start_time and end_time:
            if end_time <= start_time:
                raise forms.ValidationError('End time must be after start time.')

        return cleaned_data


from django import forms
from .models import Class


class ClassAdminForm(forms.ModelForm):
    DAYS_OF_WEEK = [
        ('saturday', 'شنبه'),
        ('sunday', 'یکشنبه'),
        ('monday', 'دوشنبه'),
        ('tuesday', 'سه‌شنبه'),
        ('wednesday', 'چهارشنبه'),
        ('thursday', 'پنج‌شنبه'),
        ('friday', 'جمعه'),
    ]

    days = forms.MultipleChoiceField(
        choices=DAYS_OF_WEEK,
        widget=forms.CheckboxSelectMultiple(),
        required=False,
        label='روزهای کلاس',
        help_text='روزهایی از هفته که این کلاس برگزار می‌شود را تیک بزنید.'
    )

    class Meta:
        model = Class
        fields = '__all__'

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk and self.instance.days:
            self.initial['days'] = self.instance.days

    def save(self, commit=True):
        instance = super().save(commit=False)
        instance.days = self.cleaned_data['days']
        if commit:
            instance.save()
        return instance