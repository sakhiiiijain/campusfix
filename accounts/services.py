from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from rest_framework.authtoken.models import Token

from .models import User


@transaction.atomic
def update_user(actor, user_id, *, role, trade, is_active):
    if not (actor.is_active and actor.is_admin):
        raise PermissionDenied("Only an admin can manage users.")
    # Lock admins in a fixed order, so two admins cannot demote each other at the same time.
    admins = list(
        User.objects.select_for_update().filter(role=User.Role.ADMIN, is_active=True).order_by("pk")
    )
    user = User.objects.select_for_update().get(pk=user_id)
    loses_admin = user in admins and (role != User.Role.ADMIN or not is_active)
    if loses_admin and len(admins) == 1:
        raise ValidationError("This is the last active admin. Promote someone else first.")
    leaves_staff = user.is_staff_member and (role != User.Role.STAFF or not is_active)
    if leaves_staff and user.jobs.active().exists():
        raise ValidationError(f"Reassign {user.name}'s open jobs first.")
    user.role, user.trade, user.is_active = role, trade, is_active
    user.save()
    if not is_active:
        Token.objects.filter(user=user).delete()
    return user


@transaction.atomic
def close_account(user):
    """Remove personal details. Reports stay, because the leak is still leaking."""
    if not user.is_student:
        raise PermissionDenied("Ask an admin to close a staff or admin account.")
    user.name = "Former student"
    user.email = f"closed-{user.pk}@deleted.invalid"
    user.is_active = False
    user.set_unusable_password()
    user.save()
    user.notifications.all().delete()
    Token.objects.filter(user=user).delete()
