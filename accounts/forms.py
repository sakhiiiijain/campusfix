from django import forms
from django.conf import settings
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError

from . import throttle
from .models import User


def check_email_allowed(email):
    email = email.strip().lower()
    domains = settings.ALLOWED_EMAIL_DOMAINS
    if domains and email.rsplit("@", 1)[-1] not in domains:
        raise ValidationError(f"Use your campus email ({', '.join('@' + d for d in domains)}).")
    if User.objects.filter(email__iexact=email).exists():
        raise ValidationError("An account with this email already exists. Try logging in.")
    return email


class RegisterForm(forms.ModelForm):
    """Creates students only. Role is never read from the request."""

    password = forms.CharField(
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
        help_text="At least 8 characters.",
    )

    class Meta:
        model = User
        fields = ["name", "email"]
        labels = {"name": "Full name", "email": "Campus email"}
        widgets = {
            "name": forms.TextInput(attrs={"autocomplete": "name", "autofocus": True}),
            "email": forms.EmailInput(attrs={"autocomplete": "email"}),
        }

    def clean_email(self):
        return check_email_allowed(self.cleaned_data["email"])

    def clean(self):
        data = super().clean()
        if data.get("password"):
            candidate = User(name=data.get("name", ""), email=data.get("email", ""))
            try:
                validate_password(data["password"], candidate)
            except ValidationError as exc:
                self.add_error("password", exc)
        return data

    def save(self, commit=True):
        data = self.cleaned_data
        return User.objects.create_user(data["email"], data["password"], name=data["name"])


class LoginForm(AuthenticationForm):
    error_messages = {
        "invalid_login": "That email and password do not match.",
        "inactive": "This account is closed.",
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].label = "Email"
        self.fields["username"].widget = forms.EmailInput(
            attrs={"autocomplete": "email", "autofocus": True}
        )

    def clean(self):
        email = self.cleaned_data.get("username")
        if throttle.login_blocked(self.request, email):
            raise ValidationError("Too many attempts. Wait 15 minutes, or reset your password.")
        try:
            return super().clean()
        except ValidationError:
            throttle.login_failed(self.request, email)
            raise


class InviteForm(forms.ModelForm):
    """An admin adds a staff member or another admin, who then chooses their own password."""

    role = forms.ChoiceField(choices=[("staff", "Staff"), ("admin", "Admin")])

    class Meta:
        model = User
        fields = ["name", "email", "role", "trade"]

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError("An account with this email already exists.")
        return email


class UserEditForm(forms.Form):
    role = forms.ChoiceField(choices=User.Role)
    trade = forms.CharField(max_length=60, required=False)
    is_active = forms.BooleanField(required=False)
