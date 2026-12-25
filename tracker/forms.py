from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User

from .models import DopamineHabit, LearningLog, Objective, PlayerNote, SelfVersion, TrainingSession, Transaction, VaultItem


class RegisterForm(UserCreationForm):
    email = forms.EmailField(required=False)

    class Meta:
        model = User
        fields = ('username', 'email')


class ObjectiveForm(forms.ModelForm):
    class Meta:
        model = Objective
        fields = ('title', 'description', 'category', 'horizon', 'difficulty', 'due_date')
        widgets = {
            'due_date': forms.DateInput(attrs={'type': 'date'}),
            'description': forms.Textarea(attrs={'rows': 2}),
        }


class TransactionForm(forms.ModelForm):
    class Meta:
        model = Transaction
        fields = ('title', 'amount', 'transaction_type', 'category', 'date', 'notes')
        widgets = {
            'date': forms.DateInput(attrs={'type': 'date'}),
            'notes': forms.Textarea(attrs={'rows': 2}),
        }


class LearningLogForm(forms.ModelForm):
    class Meta:
        model = LearningLog
        fields = ('medium', 'title', 'duration_minutes', 'resource_url', 'resource_file', 'key_takeaways', 'date')
        widgets = {
            'date': forms.DateInput(attrs={'type': 'date'}),
            'key_takeaways': forms.Textarea(attrs={'rows': 3, 'placeholder': 'Key takeaways & new information...'}),
        }


class DopamineHabitForm(forms.ModelForm):
    class Meta:
        model = DopamineHabit
        fields = ('habit_type', 'custom_name', 'start_date', 'daily_money_saved')
        widgets = {
            'start_date': forms.DateInput(attrs={'type': 'date'}),
        }


class VaultItemForm(forms.ModelForm):
    class Meta:
        model = VaultItem
        fields = ('title', 'item_type', 'url', 'file')


class PlayerNoteForm(forms.ModelForm):
    class Meta:
        model = PlayerNote
        fields = ('title', 'content')
        widgets = {
            'content': forms.Textarea(attrs={'rows': 4, 'placeholder': 'Write your motivation text or note...'}),
        }


class SelfVersionForm(forms.ModelForm):
    class Meta:
        model = SelfVersion
        fields = (
            'version_type',
            'years_offset',
            'label',
            'level',
            'balance',
            'weight_kg',
            'skills_score',
            'books_read',
            'knowledge_score',
            'self_control_score',
            'communication_score',
            'notes',
        )
        widgets = {
            'notes': forms.Textarea(attrs={'rows': 2}),
        }


class TrainingSessionForm(forms.ModelForm):
    class Meta:
        model = TrainingSession
        fields = ('sport', 'focus_area', 'duration_minutes', 'weight_kg', 'height_cm', 'sleep_hours', 'diet_on_track', 'date', 'notes')
        widgets = {
            'date': forms.DateInput(attrs={'type': 'date'}),
            'notes': forms.Textarea(attrs={'rows': 2}),
        }


class LearningLogForm(forms.ModelForm):
    class Meta:
        model = LearningLog
        fields = ('medium', 'title', 'duration_minutes', 'resource_url', 'resource_file', 'key_takeaways', 'date')
        widgets = {
            'date': forms.DateInput(attrs={'type': 'date'}),
            'key_takeaways': forms.Textarea(attrs={'rows': 3, 'placeholder': 'Key takeaways & new information...'}),
        }


class DopamineHabitForm(forms.ModelForm):
    class Meta:
        model = DopamineHabit
        fields = ('habit_type', 'custom_name', 'start_date', 'daily_money_saved')
        widgets = {
            'start_date': forms.DateInput(attrs={'type': 'date'}),
        }


class VaultItemForm(forms.ModelForm):
    class Meta:
        model = VaultItem
        fields = ('title', 'item_type', 'url', 'file')


class PlayerNoteForm(forms.ModelForm):
    class Meta:
        model = PlayerNote
        fields = ('title', 'content')
        widgets = {
            'content': forms.Textarea(attrs={'rows': 4, 'placeholder': 'Write your motivation text or note...'}),
        }


class SelfVersionForm(forms.ModelForm):
    class Meta:
        model = SelfVersion
        fields = (
            'version_type',
            'years_offset',
            'label',
            'level',
            'balance',
            'weight_kg',
            'skills_score',
            'books_read',
            'knowledge_score',
            'self_control_score',
            'communication_score',
            'notes',
        )
        widgets = {
            'notes': forms.Textarea(attrs={'rows': 2}),
        }
