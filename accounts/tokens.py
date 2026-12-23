from django.conf import settings
from django.core import signing
from django.core.mail import send_mail
from django.urls import reverse

SALT = "accounts.verify-email"
MAX_AGE = 60 * 60 * 24 * 3


def send_verification(user):
    token = signing.dumps({"id": user.pk, "email": user.email}, salt=SALT)
    link = settings.SITE_URL + reverse("verify_email", args=[token])
    send_mail(
        "Confirm your CampusFix email",
        f"Hi {user.name},\n\nConfirm this address to start reporting problems:\n{link}\n\n"
        "The link works for 3 days. If you did not sign up, ignore this email.",
        None,
        [user.email],
    )


def read_verification(token):
    return signing.loads(token, salt=SALT, max_age=MAX_AGE)
