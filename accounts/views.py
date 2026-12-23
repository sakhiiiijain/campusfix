import logging

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.contrib.auth.tokens import default_token_generator
from django.core import signing
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_POST

from . import services, throttle
from .decorators import role_required
from .forms import InviteForm, LoginForm, RegisterForm, UserEditForm
from .models import User
from .tokens import read_verification, send_verification

log = logging.getLogger(__name__)


def _try_verification_email(request, user):
    try:
        send_verification(user)
        messages.success(request, f"We sent a confirmation link to {user.email}.")
    except Exception:
        log.exception("Could not send verification email")
        messages.error(request, "We could not send the confirmation email. Try again shortly.")


@sensitive_post_parameters("password")
def register(request):
    if request.user.is_authenticated:
        return redirect("home")
    form = RegisterForm(request.POST or None)
    if request.method == "POST":
        if not throttle.allow(request, "register", 60):
            form.add_error(None, "Too many sign-ups from this network. Try again in 15 minutes.")
        elif form.is_valid():
            user = form.save()
            login(request, user)
            if settings.REQUIRE_EMAIL_VERIFICATION:
                _try_verification_email(request, user)
            return redirect("home")
    return render(request, "accounts/register.html", {"form": form})


class LoginView(auth_views.LoginView):
    template_name = "accounts/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True


class PasswordResetView(auth_views.PasswordResetView):
    template_name = "accounts/password_reset.html"
    email_template_name = "accounts/password_reset_email.txt"
    subject_template_name = "accounts/password_reset_subject.txt"
    success_url = reverse_lazy("password_reset_done")
    extra_email_context = {"site_url": settings.SITE_URL}

    def form_valid(self, form):
        if not throttle.allow(self.request, "reset", 20):
            form.add_error(None, "Too many requests. Try again in 15 minutes.")
            return self.form_invalid(form)
        return super().form_valid(form)


class PasswordResetConfirmView(auth_views.PasswordResetConfirmView):
    template_name = "accounts/password_set.html"
    success_url = reverse_lazy("login")

    def form_valid(self, form):
        response = super().form_valid(form)
        if not self.user.email_verified:  # the link reached them, so the address is theirs
            User.objects.filter(pk=self.user.pk).update(email_verified=True)
        messages.success(self.request, "Password saved. You can log in now.")
        return response


def verify_email(request, token):
    try:
        data = read_verification(token)
    except signing.BadSignature:
        messages.error(request, "That confirmation link is invalid or has expired.")
        return redirect("home")
    changed = User.objects.filter(pk=data["id"], email=data["email"]).update(email_verified=True)
    if changed:
        messages.success(request, "Email confirmed. You can report problems now.")
    return redirect("home")


@login_required
@require_POST
def resend_verification(request):
    if request.user.email_verified:
        return redirect("home")
    if throttle.allow(request, f"verify-{request.user.pk}", 3):
        _try_verification_email(request, request.user)
    else:
        messages.error(request, "Please wait 15 minutes before asking for another link.")
    return redirect("home")


@login_required
def account(request):
    if request.method == "POST":
        if not request.user.check_password(request.POST.get("password", "")):
            messages.error(request, "That password is not right, so nothing was changed.")
            return redirect("account")
        services.close_account(request.user)
        logout(request)
        messages.success(request, "Your account is closed and your details are removed.")
        return redirect("landing")
    return render(request, "accounts/account.html")


# --- Admin: people ------------------------------------------------------------


def invite_link(user):
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    return settings.SITE_URL + reverse("password_reset_confirm", args=[uid, token])


@role_required("admin")
def users(request):
    form = InviteForm(request.POST or None, initial={"role": "staff"})
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        user = User.objects.create_user(
            data["email"], None, name=data["name"], role=data["role"], trade=data["trade"]
        )
        return render(request, "accounts/invited.html", {"person": user, "link": invite_link(user)})

    people = User.objects.order_by("-is_active", "name")
    query, role = request.GET.get("q", "").strip(), request.GET.get("role", "")
    if query:
        people = people.filter(Q(name__icontains=query) | Q(email__icontains=query))
    if role in User.Role.values:
        people = people.filter(role=role)
    return render(
        request,
        "accounts/users.html",
        {
            "form": form,
            "page": Paginator(people, 30).get_page(request.GET.get("page")),
            "q": query,
            "role": role,
            "roles": User.Role.choices,
        },
    )


@role_required("admin")
def user_edit(request, pk):
    person = get_object_or_404(User, pk=pk)
    form = UserEditForm(
        request.POST or None,
        initial={"role": person.role, "trade": person.trade, "is_active": person.is_active},
    )
    if request.method == "POST" and form.is_valid():
        try:
            services.update_user(request.user, pk, **form.cleaned_data)
        except ValidationError as exc:
            form.add_error(None, exc)
        else:
            messages.success(request, f"{person.name} updated.")
            return redirect("users")
    return render(request, "accounts/user_edit.html", {"form": form, "person": person})


@role_required("admin")
@require_POST
def user_invite_link(request, pk):
    """A fresh set-password link, for someone who lost theirs."""
    person = get_object_or_404(User, pk=pk, is_active=True)
    return render(request, "accounts/invited.html", {"person": person, "link": invite_link(person)})
