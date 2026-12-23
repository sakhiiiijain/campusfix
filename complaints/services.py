"""Every rule about complaints lives here. Web views and the API both call these functions,
so a permission or locking rule cannot be enforced in one place and forgotten in the other.

Lock order, to avoid deadlocks: Location rows first, then Complaint rows, each by ascending id.
"""

from datetime import timedelta

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from accounts.models import User

from . import notify
from .models import (
    EMERGENCY_DANGER,
    AuditEvent,
    Complaint,
    DuplicateSuggestion,
    Feedback,
    Location,
    Photo,
    Report,
    StatusHistory,
)
from .similarity import similarity

S = Complaint.Status
STAFF_TRANSITIONS = {
    S.ASSIGNED: {S.IN_PROGRESS, S.ON_HOLD, S.RESOLVED},
    S.IN_PROGRESS: {S.ON_HOLD, S.RESOLVED},
    S.ON_HOLD: {S.IN_PROGRESS, S.RESOLVED},
    S.REOPENED: {S.IN_PROGRESS, S.ON_HOLD, S.RESOLVED},
}
ADMIN_TRANSITIONS = {
    S.OPEN: {S.RESOLVED, S.DISMISSED},
    S.ASSIGNED: {S.IN_PROGRESS, S.ON_HOLD, S.RESOLVED, S.DISMISSED},
    S.IN_PROGRESS: {S.ON_HOLD, S.RESOLVED, S.DISMISSED},
    S.ON_HOLD: {S.IN_PROGRESS, S.RESOLVED, S.DISMISSED},
    S.REOPENED: {S.IN_PROGRESS, S.ON_HOLD, S.RESOLVED, S.DISMISSED},
    S.RESOLVED: {S.REOPENED},
    S.DISMISSED: {S.REOPENED},
}
NOTE_REQUIRED = {S.RESOLVED, S.DISMISSED, S.ON_HOLD, S.REOPENED}


class PossibleDuplicates(Exception):
    """Raised instead of creating a complaint the student has not compared with these yet."""

    def __init__(self, matches):
        self.matches = matches  # [(complaint, score)]
        super().__init__("Similar open complaints exist at this location.")


# --- Who may do what ----------------------------------------------------------


def require_admin(user):
    if not (user.is_active and user.is_admin):
        raise PermissionDenied("Only an admin can do this.")


def require_reporter(user):
    if not (user.is_active and user.is_student):
        raise PermissionDenied("Only students can report problems.")
    if settings.REQUIRE_EMAIL_VERIFICATION and not user.email_verified:
        raise PermissionDenied("Confirm your email address before reporting.")


def visible_complaints(user):
    """Students see the shared board, staff see their own jobs, admins see everything."""
    complaints = Complaint.objects.select_related("location", "assigned_to")
    if user.is_staff_member:
        return complaints.filter(assigned_to=user)
    return complaints


def allowed_transitions(user, complaint):
    if user.is_admin:
        return ADMIN_TRANSITIONS.get(complaint.status, set())
    if user.is_staff_member and complaint.assigned_to_id == user.id:
        return STAFF_TRANSITIONS.get(complaint.status, set())
    return set()


def can_reopen(user, complaint):
    return (
        user.is_student
        and complaint.status == S.RESOLVED
        and complaint.resolved_at is not None
        and timezone.now() - complaint.resolved_at <= timedelta(days=settings.REOPEN_WINDOW_DAYS)
        and complaint.reports.filter(user=user).exists()
    )


# --- Helpers ------------------------------------------------------------------


def _lock(complaint_id):
    return Complaint.objects.select_for_update().get(pk=complaint_id)


def _lock_pair(first_id, second_id):
    locked = {
        c.pk: c
        for c in Complaint.objects.select_for_update()
        .filter(pk__in=[first_id, second_id])
        .order_by("pk")
    }
    try:
        return locked[first_id], locked[second_id]
    except KeyError as exc:
        raise ValidationError("That complaint does not exist.") from exc


def _set_status(complaint, new_status, actor, notes=""):
    """Change status and write history together. Caller holds the row lock."""
    old = complaint.status
    complaint.status = new_status
    complaint.resolved_at = timezone.now() if new_status in {S.RESOLVED, S.DISMISSED} else None
    complaint.save()
    return StatusHistory.objects.create(
        complaint=complaint, old_status=old, new_status=new_status, changed_by=actor, notes=notes
    )


def _audit(complaint, kind, actor, detail):
    AuditEvent.objects.create(complaint=complaint, kind=kind, actor=actor, detail=detail[:300])


def _attach(photos, **owner):
    for photo in photos:
        Photo.objects.create(image=photo, **owner)


def _check_rate(user):
    """Caller holds the user's row lock, so parallel requests cannot slip past the limit."""
    recent = Report.objects.filter(user=user, created_at__gte=timezone.now() - timedelta(hours=1))
    if recent.count() >= settings.MAX_REPORTS_PER_HOUR:
        raise ValidationError("You have sent a lot of reports this hour. Please try again later.")


# --- Duplicate detection ------------------------------------------------------


def find_duplicates(location_id, category, title, description="", threshold=None):
    """Open complaints at the same location and category that read like this one."""
    threshold = settings.DUPLICATE_THRESHOLD if threshold is None else threshold
    candidates = (
        Complaint.objects.active()
        .filter(location_id=location_id, category=category)
        .select_related("location")
        .prefetch_related("reports")
    )
    matches = []
    for complaint in candidates:
        texts = [complaint.title] + [
            f"{complaint.title} {r.description}" for r in complaint.reports.all()[:20]
        ]
        score = max(
            similarity(mine, theirs)
            for mine in {title, f"{title} {description}"}
            for theirs in texts
        )
        if score >= threshold:
            matches.append((complaint, score))
    return sorted(matches, key=lambda m: (-m[1], m[0].pk))


# --- Student actions ----------------------------------------------------------


def submit_complaint(
    user,
    *,
    location_id,
    category,
    title,
    description,
    danger,
    photos=(),
    submission_key,
    seen_ids=(),
):
    """Create a complaint with its first report. Returns (complaint, created).

    The Location row lock makes "look for duplicates, then insert" atomic per location. Of two
    students reporting one tap at the same moment, the second waits, then sees the first
    complaint and gets PossibleDuplicates instead of silently creating a copy.
    `seen_ids` are complaints the student was shown and said are different.
    """
    require_reporter(user)
    with transaction.atomic():
        try:
            location = Location.objects.select_for_update().get(pk=location_id, is_active=True)
        except Location.DoesNotExist as exc:
            raise ValidationError("Choose a location from the list.") from exc
        User.objects.select_for_update().get(pk=user.pk)

        existing = Complaint.objects.filter(submission_key=submission_key).first()
        if existing:
            if existing.reports.filter(user=user).exists():
                return existing, False
            raise ValidationError("This form was already used. Please start a new report.")
        _check_rate(user)

        matches = find_duplicates(location.pk, category, title, description)
        if any(c.pk not in seen_ids for c, _ in matches):
            raise PossibleDuplicates(matches)

        complaint = Complaint.objects.create(
            location=location,
            category=category,
            title=title,
            danger=danger,
            submission_key=submission_key,
        )
        report = Report.objects.create(complaint=complaint, user=user, description=description)
        _attach(photos, report=report)
        StatusHistory.objects.create(complaint=complaint, new_status=S.OPEN, changed_by=user)
        DuplicateSuggestion.objects.bulk_create(
            DuplicateSuggestion(
                complaint=match,
                user=user,
                created_complaint=complaint,
                score=score,
                decision=DuplicateSuggestion.Decision.DIFFERENT,
            )
            for match, score in matches
        )
        if danger == EMERGENCY_DANGER:
            notify.emergency(complaint)
    return complaint, True


def support_complaint(user, complaint_id, *, description="", photos=(), suggested_score=None):
    """Me Too. Returns (report, created); a repeat click returns the first report unchanged."""
    require_reporter(user)
    with transaction.atomic():
        complaint = _lock(complaint_id)
        User.objects.select_for_update().get(pk=user.pk)
        existing = complaint.reports.filter(user=user).first()
        if existing:
            return existing, False
        if not complaint.is_active:
            raise ValidationError("This complaint is closed, so it can no longer be supported.")
        _check_rate(user)
        try:
            with transaction.atomic():
                report = Report.objects.create(
                    complaint=complaint, user=user, description=description
                )
        except IntegrityError:
            # The unique constraint is the last line of defence behind the lock.
            return complaint.reports.get(user=user), False
        _attach(photos, report=report)
        if suggested_score is not None:
            DuplicateSuggestion.objects.create(
                complaint=complaint,
                user=user,
                score=suggested_score,
                decision=DuplicateSuggestion.Decision.SAME,
            )
    return report, True


def reopen_complaint(user, complaint_id, *, notes, photos=()):
    if not notes.strip():
        raise ValidationError("Say what is still wrong.")
    with transaction.atomic():
        complaint = _lock(complaint_id)
        if not user.is_student or not complaint.reports.filter(user=user).exists():
            raise PermissionDenied("Only a student who reported this can reopen it.")
        if not can_reopen(user, complaint):
            raise ValidationError(
                f"Only repairs marked resolved in the last {settings.REOPEN_WINDOW_DAYS} days "
                "can be reopened. Please send a new report."
            )
        entry = _set_status(complaint, S.REOPENED, user, notes)
        _attach(photos, update=entry)
        notify.reopened(complaint, user)
    return complaint


def give_feedback(user, complaint_id, *, rating, comment=""):
    with transaction.atomic():
        complaint = _lock(complaint_id)
        if not user.is_student or not complaint.reports.filter(user=user).exists():
            raise PermissionDenied("Only a student who reported this can rate the repair.")
        if complaint.status != S.RESOLVED:
            raise ValidationError("You can rate a repair once it is marked resolved.")
        feedback, _ = Feedback.objects.update_or_create(
            complaint=complaint, user=user, defaults={"rating": rating, "comment": comment}
        )
    return feedback


# --- Staff and admin actions --------------------------------------------------


def change_status(user, complaint_id, new_status, *, notes="", photos=()):
    with transaction.atomic():
        complaint = _lock(complaint_id)
        if not user.is_admin and not (user.is_staff_member and complaint.assigned_to_id == user.id):
            raise PermissionDenied("Only the assigned staff member or an admin can do this.")
        if new_status not in allowed_transitions(user, complaint):
            label = dict(S.choices).get(new_status, new_status)
            raise ValidationError(
                f"A complaint that is “{complaint.get_status_display()}” cannot move to “{label}”."
            )
        if new_status in NOTE_REQUIRED and not notes.strip():
            raise ValidationError("Add a note explaining this change.")
        entry = _set_status(complaint, new_status, user, notes)
        _attach(photos, update=entry)
        notify.status_changed(complaint, entry)
    return complaint


def assign(user, complaint_id, staff_id):
    require_admin(user)
    with transaction.atomic():
        complaint = _lock(complaint_id)
        if not complaint.is_active:
            raise ValidationError("Only open complaints can be assigned.")
        staff = User.objects.filter(pk=staff_id, role=User.Role.STAFF, is_active=True).first()
        if not staff:
            raise ValidationError("Choose an active staff member.")
        previous = complaint.assigned_to
        if previous == staff:
            return complaint
        complaint.assigned_to = staff
        detail = f"Reassigned from {previous} to {staff}" if previous else f"Assigned to {staff}"
        if complaint.status == S.ASSIGNED:
            complaint.save()
        else:
            # Students read this note, so it names the trade and not the person.
            _set_status(complaint, S.ASSIGNED, user, staff.trade)
        _audit(complaint, AuditEvent.Kind.ASSIGNED, user, detail)
        notify.assigned(complaint, previous)
    return complaint


def set_danger(user, complaint_id, danger, *, reason=""):
    """Correct or confirm a student's danger level."""
    require_admin(user)
    if danger not in Complaint.Danger.values:
        raise ValidationError("Danger must be between 1 and 5.")
    with transaction.atomic():
        complaint = _lock(complaint_id)
        old = complaint.danger
        complaint.danger = danger
        complaint.danger_confirmed = True
        complaint.save()
        detail = f"Confirmed at {danger}" if old == danger else f"Changed from {old} to {danger}"
        if reason:
            detail += f": {reason}"
        _audit(complaint, AuditEvent.Kind.DANGER, user, detail)
        if danger == EMERGENCY_DANGER and old != danger:
            notify.emergency(complaint)
    return complaint


def set_priority_override(user, complaint_id, value, *, reason=""):
    """Replace the calculated score, or pass None to go back to it."""
    require_admin(user)
    if value is not None and not 0 <= value <= 999:
        raise ValidationError("The override must be between 0 and 999.")
    if value is not None and not reason.strip():
        raise ValidationError("Give a reason for overriding the score.")
    with transaction.atomic():
        complaint = _lock(complaint_id)
        complaint.priority_override = value
        complaint.save()
        detail = "Override removed" if value is None else f"Score set to {value}: {reason}"
        _audit(complaint, AuditEvent.Kind.PRIORITY, user, detail)
    return complaint


def merge(user, source_id, target_id):
    """Fold `source` into `target`.

    Reports move across, except where the student already reported the target: that copy stays
    on the source so nothing a student wrote is lost and nobody is counted twice.
    """
    require_admin(user)
    if source_id == target_id:
        raise ValidationError("Choose two different complaints.")
    with transaction.atomic():
        source, target = _lock_pair(source_id, target_id)
        if not (source.is_active and target.is_active):
            raise ValidationError("Both complaints must be open to merge them.")
        already = target.reports.values_list("user_id", flat=True)
        moved = source.reports.exclude(user_id__in=list(already)).update(complaint=target)
        source.merged_from.update(merged_into=target)
        source.merged_into = target
        _set_status(source, S.MERGED, user, f"Merged into #{target.pk}")
        if source.danger > target.danger:
            target.danger, target.danger_confirmed = source.danger, source.danger_confirmed
        target.waiting_since = min(source.waiting_since, target.waiting_since)
        target.save()
        detail = f"Merged #{source.pk} into #{target.pk}, {moved} report(s) moved"
        for complaint in (source, target):
            _audit(complaint, AuditEvent.Kind.MERGE, user, detail)
        notify.merged(source, target)
    return target


def split(user, complaint_id, report_ids, *, title, category, danger, location_id=None):
    """Move some reports out into a new complaint. At least one report must stay behind."""
    require_admin(user)
    with transaction.atomic():
        location = None
        if location_id is not None:
            location = Location.objects.filter(pk=location_id, is_active=True).first()
            if not location:
                raise ValidationError("Choose a location from the list.")
        complaint = _lock(complaint_id)
        if not complaint.is_active:
            raise ValidationError("Only open complaints can be split.")
        chosen = complaint.reports.filter(pk__in=report_ids)
        if not chosen or len(chosen) != len(set(report_ids)):
            raise ValidationError("Choose reports that belong to this complaint.")
        if len(chosen) == complaint.reports.count():
            raise ValidationError("Leave at least one report on the original complaint.")
        new = Complaint.objects.create(
            location=location or complaint.location,
            category=category,
            title=title,
            danger=danger,
            danger_confirmed=True,
            waiting_since=min(r.created_at for r in chosen),
        )
        StatusHistory.objects.create(
            complaint=new, new_status=S.OPEN, changed_by=user, notes=f"Split from #{complaint.pk}"
        )
        count = chosen.update(complaint=new)
        detail = f"Split {count} report(s) from #{complaint.pk} into #{new.pk}"
        for item in (complaint, new):
            _audit(item, AuditEvent.Kind.SPLIT, user, detail)
        notify.split(new)
    return new
