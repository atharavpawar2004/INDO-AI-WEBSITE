from django import forms
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
import re

class SignupForm(forms.Form):
    username = forms.CharField(
        max_length=150, 
        label='Username',
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Enter username'
        })
    )
    email = forms.EmailField(
        label='Email',
        widget=forms.EmailInput(attrs={
            'class': 'form-control',
            'placeholder': 'Enter email address'
        })
    )
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': 'Enter password'
        }), 
        label='Password',
        min_length=8
    )
    confirm_password = forms.CharField(
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': 'Confirm password'
        }), 
        label='Confirm Password'
    )

    def clean_username(self):
        username = self.cleaned_data['username']
        
        if not re.match(r'^[a-zA-Z0-9_]+$', username):
            raise ValidationError("Username can only contain letters, numbers, and underscores.")
        
        if User.objects.filter(username=username).exists():
            raise ValidationError("Username already exists. Please choose a different one.")
        
        return username

    def clean_email(self):
        email = self.cleaned_data['email'].lower()
        
        # if User.objects.filter(email=email).exists():
        #     raise ValidationError("Email already registered. Please use a different email.")
        
        return email

    def clean_password(self):
        password = self.cleaned_data['password']
        
        if len(password) < 8:
            raise ValidationError("Password must be at least 8 characters long.")
        
        if password.isdigit():
            raise ValidationError("Password cannot be entirely numeric.")
            
        if not any(char.isupper() for char in password):
            raise ValidationError("Password must contain at least one uppercase letter.")
            
        if not any(char.isdigit() for char in password):
            raise ValidationError("Password must contain at least one digit.")
        
        return password

    def clean(self):
        cleaned_data = super().clean()
        password = cleaned_data.get("password")
        confirm_password = cleaned_data.get("confirm_password")
        
        if password and confirm_password and password != confirm_password:
            raise ValidationError("Passwords do not match.")
        
        return cleaned_data