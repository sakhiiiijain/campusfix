from django.conf import settings
from django.core.management.base import BaseCommand

from accounts.models import User
from accounts.views import invite_link


class Command(BaseCommand):
    help = "Create the first admin and print a one-time link where they set their own password."

    def add_arguments(self, parser):
        parser.add_argument("--email", required=True)
        parser.add_argument("--name", default="Administrator")

    def handle(self, *args, email, name, **options):
        email = email.strip().lower()
        user = User.objects.filter(email=email).first()
        never_logged_in = user and user.is_admin and not user.has_usable_password()
        others = User.objects.filter(role=User.Role.ADMIN, is_active=True).exclude(email=email)
        if others.exists() or (user and user.is_admin and not never_logged_in):
            self.stdout.write("An active admin already exists. Nothing changed.")
            return
        if user:
            user.role, user.is_active = User.Role.ADMIN, True
            user.save()
        else:
            user = User.objects.create_user(email, None, name=name, role=User.Role.ADMIN)
        days = settings.PASSWORD_RESET_TIMEOUT // 86400
        self.stdout.write(f"Admin ready. Set a password here within {days} days:")
        self.stdout.write(invite_link(user))
