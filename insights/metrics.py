"""Every number on the analytics pages, computed from stored rows on request.

A metric with no data is None and the page says "No data yet". Nothing is estimated.
"""

from datetime import timedelta

from django.db.models import Avg, Count, F, Min, Q
from django.db.models.functions import TruncWeek
from django.utils import timezone

from accounts.models import User
from complaints.models import (
    Complaint,
    DuplicateSuggestion,
    Feedback,
    Report,
    StatusHistory,
)

from .models import DailyActivity

S = Complaint.Status
STAGES = [20, 50, 100]


def _ratio(part, whole):
    return round(part / whole, 3) if whole else None


def _mean_hours(durations):
    durations = list(durations)
    if not durations:
        return None
    return round(sum(d.total_seconds() for d in durations) / len(durations) / 3600, 1)


def active_users(days):
    since = timezone.localdate() - timedelta(days=days - 1)
    return DailyActivity.objects.filter(date__gte=since).values("user").distinct().count()


def resolution_hours():
    """Mean time from the first report to the latest "resolved", for resolved complaints."""
    resolved = Complaint.objects.filter(status=S.RESOLVED)
    return _mean_hours(
        end - start for start, end in resolved.values_list("created_at", "resolved_at")
    )


def staff_response_hours():
    """Mean time from first assignment to the first update made by a staff member."""
    rows = (
        StatusHistory.objects.values("complaint")
        .annotate(
            assigned=Min("changed_at", filter=Q(new_status=S.ASSIGNED)),
            responded=Min("changed_at", filter=Q(changed_by__role=User.Role.STAFF)),
        )
        .filter(assigned__isnull=False, responded__gt=F("assigned"))
    )
    return _mean_hours(r["responded"] - r["assigned"] for r in rows)


def duplicate_quality():
    """Precision and recall of duplicate suggestions, judged by people.

    Correct = the student said "same issue", or said "different" and an admin later merged
              the pair anyway.
    Wrong   = the student said "different" and nobody has merged the pair.
    Missed  = an admin merged two complaints that the matcher never linked.
    """
    said = DuplicateSuggestion.objects
    same = said.filter(decision=DuplicateSuggestion.Decision.SAME).count()
    different = said.filter(decision=DuplicateSuggestion.Decision.DIFFERENT)
    later_merged = different.filter(
        Q(created_complaint__merged_into=F("complaint"))
        | Q(complaint__merged_into=F("created_complaint"))
    ).count()
    correct, wrong = same + later_merged, different.count() - later_merged

    linked = set()
    for a, b in different.values_list("created_complaint", "complaint"):
        linked |= {(a, b), (b, a)}
    merges = Complaint.objects.filter(status=S.MERGED).values_list("pk", "merged_into")
    missed = sum(1 for pair in merges if tuple(pair) not in linked)
    return {
        "correct": correct,
        "wrong": wrong,
        "missed": missed,
        "precision": _ratio(correct, correct + wrong),
        "recall": _ratio(correct, correct + missed),
    }


def summary():
    complaints = Complaint.objects.exclude(status=S.MERGED)
    real = complaints.count()
    reports = Report.objects.count()
    rating = Feedback.objects.aggregate(mean=Avg("rating"), n=Count("id"))
    reopened = (
        StatusHistory.objects.filter(new_status=S.REOPENED).values("complaint").distinct().count()
    )
    ever_resolved = (
        StatusHistory.objects.filter(new_status=S.RESOLVED).values("complaint").distinct().count()
    )
    return {
        "registered_users": User.objects.filter(is_active=True).count(),
        "registered_students": User.objects.filter(is_active=True, role="student").count(),
        "active_users_7d": active_users(7),
        "active_users_30d": active_users(30),
        "complaints_submitted": real,
        "complaints_active": complaints.active().count(),
        "complaints_resolved": complaints.filter(status=S.RESOLVED).count(),
        "emergencies_open": Complaint.objects.emergencies().count(),
        "reports_total": reports,
        "reports_per_complaint": round(reports / real, 2) if real else None,
        "avg_resolution_hours": resolution_hours(),
        "staff_response_hours": staff_response_hours(),
        "complaints_reopened": reopened,
        "reopen_rate": _ratio(reopened, ever_resolved),
        "satisfaction": round(rating["mean"], 2) if rating["n"] else None,
        "satisfaction_count": rating["n"],
        "duplicates": duplicate_quality(),
    }


def weekly(weeks=8):
    """Complaints opened and resolved per week, with empty weeks kept as zero."""
    monday = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)
    monday -= timedelta(days=monday.weekday())
    starts = [monday - timedelta(weeks=i) for i in reversed(range(weeks))]

    def per_week(queryset, field):
        rows = (
            queryset.filter(**{f"{field}__gte": starts[0]})
            .annotate(week=TruncWeek(field))
            .values("week")
            .annotate(n=Count("id"))
        )
        return {timezone.localtime(r["week"]).date(): r["n"] for r in rows}

    opened = per_week(Complaint.objects.exclude(status=S.MERGED), "created_at")
    resolved = per_week(StatusHistory.objects.filter(new_status=S.RESOLVED), "changed_at")
    return [
        {
            "label": s.strftime("%-d %b"),
            "opened": opened.get(s.date(), 0),
            "resolved": resolved.get(s.date(), 0),
        }
        for s in starts
    ]


def by_category():
    labels = dict(Complaint.Category.choices)
    rows = (
        Complaint.objects.exclude(status=S.MERGED)
        .values("category")
        .annotate(n=Count("id"), active=Count("id", filter=Q(status__in=Complaint.ACTIVE)))
        .order_by("-n", "category")
    )
    return [{"label": labels[r["category"]], "value": r["n"], "active": r["active"]} for r in rows]


def by_building():
    rows = (
        Complaint.objects.exclude(status=S.MERGED)
        .values("location__building")
        .annotate(n=Count("id"))
        .order_by("-n", "location__building")[:10]
    )
    return [{"label": r["location__building"], "value": r["n"]} for r in rows]


def recurring(days=90, minimum=3):
    """Same place, same category, reported as separate complaints again and again."""
    since = timezone.now() - timedelta(days=days)
    labels = dict(Complaint.Category.choices)
    base = Complaint.objects.exclude(status__in=[S.MERGED, S.DISMISSED]).filter(
        created_at__gte=since
    )
    rows = (
        base.values(
            "location",
            "category",
            "location__building",
            "location__block",
            "location__floor",
            "location__room",
        )
        .annotate(n=Count("id"), active=Count("id", filter=Q(status__in=Complaint.ACTIVE)))
        .filter(n__gte=minimum)
        .order_by("-n")[:20]
    )
    return [{**r, "category_label": labels[r["category"]]} for r in rows]


def staff_load():
    return (
        User.objects.filter(role=User.Role.STAFF, is_active=True)
        .annotate(
            open_jobs=Count("jobs", filter=Q(jobs__status__in=Complaint.ACTIVE)),
            done_jobs=Count("jobs", filter=Q(jobs__status=S.RESOLVED)),
        )
        .order_by("-open_jobs", "name")
    )


def pilot():
    """Pilot targets next to what actually happened. Targets are goals, not results."""
    data = summary()
    students = data["registered_students"]
    reporters = Report.objects.filter(user__is_active=True).values("user").distinct().count()
    resolved_in_week = Complaint.objects.filter(
        status=S.RESOLVED,
        resolved_at__lte=F("created_at") + timedelta(days=7),
    ).count()
    submitted = data["complaints_submitted"]
    responded = data["staff_response_hours"]
    return {
        "stages": [
            {"goal": goal, "have": min(students, goal), "reached": students >= goal}
            for goal in STAGES
        ],
        "students": students,
        "checks": [
            _check(
                "Students who reported or supported something",
                _ratio(reporters, students),
                0.4,
                "%",
            ),
            _check("Complaints resolved", _ratio(data["complaints_resolved"], submitted), 0.6, "%"),
            _check(
                "Complaints resolved within 7 days", _ratio(resolved_in_week, submitted), 0.5, "%"
            ),
            _check("Mean staff response", responded, 24, "h", lower=True),
            _check("Repairs reopened", data["reopen_rate"], 0.15, "%", lower=True),
            _check("Mean satisfaction", data["satisfaction"], 4.0, "/5"),
            _check(
                "Duplicate suggestions that were right", data["duplicates"]["precision"], 0.7, "%"
            ),
        ],
    }


def _check(name, value, target, unit, lower=False):
    def show(number):
        return f"{number * 100:.0f}%" if unit == "%" else f"{number:g}{unit}"

    met = None if value is None else (value <= target if lower else value >= target)
    return {
        "name": name,
        "value": None if value is None else show(value),
        "target": ("at most " if lower else "at least ") + show(target),
        "met": met,
    }
