"""In-app notifications, plus email for the few events that deserve one.

Rows are written inside the caller's transaction. Email goes out only after it commits, and a
mail failure is logged, never shown to the person who triggered it.
"""

import logging

from django.conf import settings
from django.core.mail import EmailMessage
from django.db import transaction
from django.urls import reverse

from accounts.models import User

from .models import Notification

log = logging.getLogger(__name__)


def _send(users, complaint, text, *, email_subject=None):
    users = list(users)
    Notification.objects.bulk_create(
        Notification(user=user, complaint=complaint, text=text[:300]) for user in users
    )
    recipients = [u.email for u in users]
    if email_subject and recipients:
        link = settings.SITE_URL + reverse("complaint_detail", args=[complaint.pk])
        body = f"{text}\n\n{link}\n\nCampusFix"
        transaction.on_commit(lambda: _email(email_subject, body, recipients))


def _email(subject, body, recipients):
    try:
        EmailMessage(subject, body, bcc=recipients).send()
    except Exception:
        log.exception("Could not send notification email")


def _reporters(complaint):
    return User.objects.filter(reports__complaint=complaint, is_active=True).distinct()


def _admins():
    return User.objects.filter(role=User.Role.ADMIN, is_active=True)


def emergency(complaint):
    _send(
        _admins(),
        complaint,
        f"Emergency reported: {complaint.title}, {complaint.location}",
        email_subject=f"[Emergency] {complaint.title}",
    )


def assigned(complaint, previous):
    _send(
        [complaint.assigned_to],
        complaint,
        f"New job for you: {complaint.title}, {complaint.location}",
        email_subject=f"New job: {complaint.title}",
    )
    if previous:
        _send([previous], complaint, f"“{complaint.title}” was reassigned to someone else")
    _send(_reporters(complaint), complaint, f"Someone has been assigned to “{complaint.title}”")


def status_changed(complaint, entry):
    text = f"“{complaint.title}” is now {complaint.get_status_display().lower()}"
    resolved = complaint.status == complaint.Status.RESOLVED
    _send(
        _reporters(complaint),
        complaint,
        text + (". Is it really fixed? Rate it or reopen it." if resolved else ""),
        email_subject=f"Fixed? {complaint.title}" if resolved else None,
    )
    if complaint.assigned_to and complaint.assigned_to != entry.changed_by:
        _send([complaint.assigned_to], complaint, text)


def reopened(complaint, by):
    people = {u.pk: u for u in _admins()}
    if complaint.assigned_to and complaint.assigned_to.is_active:
        people[complaint.assigned_to_id] = complaint.assigned_to
    _send(people.values(), complaint, f"Reopened by a student: {complaint.title}")


def merged(source, target):
    _send(
        _reporters(target).exclude(pk__in=source.reports.values("user_id")),
        target,
        f"Reports about the same problem were combined into “{target.title}”",
    )


def split(new):
    _send(_reporters(new), new, f"Your report is now tracked separately as “{new.title}”")
