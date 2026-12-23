from django.db.models import Q

from .models import Complaint

SORTS = {
    "urgent": ("tier", "-score", "waiting_since", "id"),
    "newest": ("-created_at", "-id"),
    "oldest": ("waiting_since", "id"),
    "supported": ("-unique_reports", "-score", "id"),
}
STATUS_GROUPS = {
    "active": Complaint.ACTIVE,
    "unassigned": [Complaint.Status.OPEN],
    "closed": [Complaint.Status.RESOLVED, Complaint.Status.DISMISSED],
}


def apply_filters(queryset, params, user):
    """Search, filter and sort shared by the web lists and the API. Unknown values are ignored."""
    query = params.get("q", "").strip()[:100]
    for word in query.split()[:6]:
        condition = (
            Q(title__icontains=word)
            | Q(location__building__icontains=word)
            | Q(location__block__iexact=word)
            | Q(location__room__icontains=word)
            | Q(reports__description__icontains=word)
        )
        if word.lstrip("#").isascii() and word.lstrip("#").isdigit() and len(word) < 10:
            condition |= Q(pk=int(word.lstrip("#")))
        # A subquery, so the join cannot disturb the report count used for the score.
        queryset = queryset.filter(pk__in=Complaint.objects.filter(condition).values("pk"))

    status = params.get("status", "")
    if status in STATUS_GROUPS:
        queryset = queryset.filter(status__in=STATUS_GROUPS[status])
    elif status in Complaint.Status.values:
        queryset = queryset.filter(status=status)
    elif status != "all":
        queryset = queryset.exclude(status=Complaint.Status.MERGED)

    if params.get("category") in Complaint.Category.values:
        queryset = queryset.filter(category=params["category"])
    if params.get("building"):
        queryset = queryset.filter(location__building=params["building"])
    if params.get("danger") in {"1", "2", "3", "4", "5"}:
        queryset = queryset.filter(danger=int(params["danger"]))
    if params.get("mine"):
        mine = Complaint.objects.filter(reports__user=user).values("pk")
        queryset = queryset.filter(pk__in=mine)
    return queryset.with_priority().order_by(*SORTS.get(params.get("sort"), SORTS["urgent"]))
