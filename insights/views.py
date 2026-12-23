from django.shortcuts import render

from accounts.decorators import role_required
from complaints.models import Complaint

from . import metrics


@role_required("admin")
def manage(request):
    complaints = Complaint.objects.select_related("location", "assigned_to")
    return render(
        request,
        "insights/manage.html",
        {
            "emergencies": complaints.emergencies().by_urgency(),
            "top": complaints.active().exclude(danger=5).by_urgency()[:8],
            "unassigned": complaints.active().filter(assigned_to__isnull=True).count(),
            "active": complaints.active().count(),
            "reopened": complaints.filter(status="reopened").count(),
            "unconfirmed": complaints.active()
            .filter(danger__gte=4, danger_confirmed=False)
            .count(),
            "staff": metrics.staff_load(),
            "recurring": metrics.recurring()[:5],
        },
    )


@role_required("admin")
def analytics(request):
    weekly, categories, buildings = metrics.weekly(), metrics.by_category(), metrics.by_building()
    return render(
        request,
        "insights/analytics.html",
        {
            "m": metrics.summary(),
            "weekly": weekly,
            "categories": categories,
            "buildings": buildings,
            "recurring": metrics.recurring(),
            "charts": {"weekly": weekly, "categories": categories, "buildings": buildings},
        },
    )


@role_required("admin")
def pilot(request):
    return render(request, "insights/pilot.html", {"p": metrics.pilot()})
