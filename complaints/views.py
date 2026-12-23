import csv
import io
import re

import segno
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.files.storage import default_storage
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.safestring import mark_safe
from django.views.decorators.http import require_GET, require_POST

from accounts.decorators import role_required
from accounts.models import User

from . import services
from .filters import apply_filters
from .forms import (
    ComplaintForm,
    DangerForm,
    FeedbackForm,
    LocationForm,
    NoteForm,
    PriorityForm,
    SplitForm,
    StatusForm,
    SupportForm,
)
from .models import Complaint, Location, Report

PAGE = 20


def landing(request):
    return redirect("home") if request.user.is_authenticated else render(request, "landing.html")


def healthz(request):
    Location.objects.exists()  # proves the database answers
    return HttpResponse("ok", content_type="text/plain")


@login_required
def home(request):
    user = request.user
    if user.is_admin:
        return redirect("manage")
    if user.is_staff_member:
        return redirect("jobs")
    mine = (
        services.visible_complaints(user)
        .filter(pk__in=Report.objects.filter(user=user).values("complaint"))
        .with_priority()
        .order_by("-updated_at")
    )
    counts = Complaint.objects.filter(reports__user=user).aggregate(
        active=Count("id", filter=Q(status__in=Complaint.ACTIVE), distinct=True),
        resolved=Count("id", filter=Q(status="resolved"), distinct=True),
    )
    buildings = Location.objects.filter(complaints__reports__user=user).values("building")
    nearby = (
        services.visible_complaints(user)
        .active()
        .filter(location__building__in=buildings)
        .exclude(reports__user=user)
        .by_urgency()[:5]
    )
    to_rate = (
        services.visible_complaints(user)
        .filter(status="resolved", reports__user=user)
        .exclude(feedback__user=user)
        .order_by("-resolved_at")[:3]
    )
    return render(
        request,
        "complaints/home.html",
        {"mine": mine[:8], "counts": counts, "nearby": nearby, "to_rate": to_rate},
    )


def _list_context(request, queryset):
    params = request.GET.copy()
    page = Paginator(apply_filters(queryset, params, request.user), PAGE).get_page(
        params.pop("page", ["1"])[-1]
    )
    used = [k for k in ("q", "status", "category", "building", "danger", "mine") if params.get(k)]
    return {
        "page": page,
        "params": params,
        "querystring": params.urlencode(),
        "filtered": bool(used),
        "categories": Complaint.Category.choices,
        "statuses": Complaint.Status.choices,
        "buildings": Location.objects.values_list("building", flat=True)
        .distinct()
        .order_by("building"),
    }


@role_required("student")
def board(request):
    return render(
        request,
        "complaints/board.html",
        _list_context(request, services.visible_complaints(request.user)),
    )


# --- Reporting ----------------------------------------------------------------


@require_GET
@login_required
def locations_json(request):
    """{building: {block: {floor: [[id, room], ...]}}} for the location picker."""
    tree = {}
    rows = Location.objects.filter(is_active=True).values_list(
        "id", "building", "block", "floor", "room"
    )
    for pk, building, block, floor, room in rows:
        tree.setdefault(building, {}).setdefault(block, {}).setdefault(floor, []).append([pk, room])
    return JsonResponse(tree)


@role_required("student")
def complaint_new(request):
    initial = {}
    if request.GET.get("location", "").isdecimal():  # from a QR sticker
        initial["location"] = request.GET["location"][:9]
    form = ComplaintForm(request.POST or None, request.FILES or None, initial=initial)
    matches = []
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        seen = {int(i) for i in request.POST.getlist("seen") if i.isdecimal() and len(i) < 10}
        try:
            complaint, created = services.submit_complaint(
                request.user,
                location_id=data["location"].pk,
                category=data["category"],
                title=data["title"],
                description=data["description"],
                danger=data["danger"],
                photos=data["photos"],
                submission_key=data["submission_key"],
                seen_ids=seen,
            )
        except services.PossibleDuplicates as exc:
            matches = exc.matches
        except ValidationError as exc:
            form.add_error(None, exc)
        else:
            if created:
                messages.success(request, "Reported. We will tell you when something changes.")
            return redirect("complaint_detail", pk=complaint.pk)
    return render(
        request,
        "complaints/new.html",
        {"form": form, "matches": matches, "had_photos": bool(request.FILES)},
        status=409 if matches else 200,
    )


@require_POST
@role_required("student")
def check_duplicates(request):
    """HTML fragment with likely duplicates. Called by the form before it submits."""
    form = ComplaintForm(request.POST)
    form.is_valid()
    data = form.cleaned_data
    matches = []
    if data.get("location") and data.get("category") and data.get("title"):
        matches = services.find_duplicates(
            data["location"].pk, data["category"], data["title"], data.get("description", "")
        )
    if not matches:
        return HttpResponse(status=204)
    return render(request, "complaints/_matches.html", {"matches": matches})


def _visible(request, pk):
    """404, not 403, so staff cannot probe which complaint numbers exist."""
    return get_object_or_404(services.visible_complaints(request.user), pk=pk)


@login_required
def complaint_detail(request, pk):
    user = request.user
    complaint = get_object_or_404(
        services.visible_complaints(user).select_related("merged_into").with_priority(), pk=pk
    )
    user.notifications.filter(complaint=complaint, read_at__isnull=True).update(
        read_at=timezone.now()
    )
    reports = list(complaint.reports.select_related("user").prefetch_related("photos"))
    history = list(complaint.history.select_related("changed_by").prefetch_related("photos"))
    context = {
        "c": complaint,
        "reports": reports,
        "my_report": next((r for r in reports if r.user_id == user.id), None),
        "history": history,
        "transitions": [
            (value, label)
            for value, label in Complaint.Status.choices
            if value in services.allowed_transitions(user, complaint)
        ],
        "can_reopen": services.can_reopen(user, complaint),
        "my_feedback": complaint.feedback.filter(user=user).first(),
        "merged_from": complaint.merged_from.all(),
        "override": complaint.events.filter(kind="priority").last()
        if complaint.priority_override is not None
        else None,
    }
    if user.is_admin:
        context |= {
            "events": complaint.events.select_related("actor"),
            "feedback": complaint.feedback.select_related("user"),
            "staff": User.objects.filter(role="staff", is_active=True).annotate(
                open_jobs=Count("jobs", filter=Q(jobs__status__in=Complaint.ACTIVE))
            ),
            "dangers": Complaint.Danger.choices,
            "categories": Complaint.Category.choices,
            "merge_options": _merge_options(complaint) if complaint.is_active else [],
        }
    return render(request, "complaints/detail.html", context)


def _merge_options(complaint):
    """Other open complaints in the same building and category, best text match first."""
    first = complaint.reports.first()
    text = f"{complaint.title} {first.description if first else ''}"
    others = (
        Complaint.objects.active()
        .filter(location__building=complaint.location.building, category=complaint.category)
        .exclude(pk=complaint.pk)
        .select_related("location")[:50]
    )
    scored = [(o, services.similarity(text, o.title)) for o in others]
    return sorted(scored, key=lambda pair: -pair[1])[:10]


# --- Actions on one complaint -------------------------------------------------


def _act(request, pk, form, action, success):
    """Run a service call from a small form on the detail page and report the outcome."""
    if not form.is_valid():
        for errors in form.errors.values():
            for error in errors:
                messages.error(request, error)
        return redirect("complaint_detail", pk=pk)
    try:
        action(form.cleaned_data)
    except ValidationError as exc:
        messages.error(request, " ".join(exc.messages))
    else:
        messages.success(request, success)
    return redirect("complaint_detail", pk=pk)


@require_POST
@role_required("student")
def support(request, pk):
    complaint = _visible(request, pk)

    def action(data):
        score = None
        if request.POST.get("from_suggestion") and data["title"]:
            found = services.find_duplicates(
                complaint.location_id, complaint.category, data["title"], data["description"]
            )
            score = next((s for c, s in found if c.pk == complaint.pk), None)
        services.support_complaint(
            request.user,
            pk,
            description=data["description"],
            photos=data["photos"],
            suggested_score=score,
        )

    form = SupportForm(request.POST, request.FILES)
    return _act(request, pk, form, action, "Added. You will hear when this changes.")


@require_POST
@role_required("student")
def reopen(request, pk):
    _visible(request, pk)
    form = NoteForm(request.POST, request.FILES)
    return _act(
        request,
        pk,
        form,
        lambda d: services.reopen_complaint(request.user, pk, **d),
        "Reopened. The team has been told.",
    )


@require_POST
@role_required("student")
def feedback(request, pk):
    _visible(request, pk)
    form = FeedbackForm(request.POST)
    return _act(
        request,
        pk,
        form,
        lambda d: services.give_feedback(request.user, pk, **d),
        "Thanks for rating this repair.",
    )


@require_POST
@role_required("staff", "admin")
def change_status(request, pk):
    _visible(request, pk)
    form = StatusForm(request.POST, request.FILES)
    return _act(
        request,
        pk,
        form,
        lambda d: services.change_status(
            request.user, pk, d["status"], notes=d["notes"], photos=d["photos"]
        ),
        "Status updated.",
    )


class _Free:
    """Stands in for a form when a view has already read its one value."""

    def __init__(self, **data):
        self.cleaned_data = data
        self.errors = {}

    def is_valid(self):
        return True


def _number(request, name):
    value = request.POST.get(name, "").strip().lstrip("#")
    return int(value) if value.isdecimal() and len(value) < 10 else 0


@require_POST
@role_required("admin")
def assign(request, pk):
    _visible(request, pk)
    return _act(
        request,
        pk,
        _Free(staff=_number(request, "staff")),
        lambda d: services.assign(request.user, pk, d["staff"]),
        "Assigned.",
    )


@require_POST
@role_required("admin")
def danger(request, pk):
    _visible(request, pk)
    return _act(
        request,
        pk,
        DangerForm(request.POST),
        lambda d: services.set_danger(request.user, pk, d["danger"], reason=d["reason"]),
        "Danger level saved.",
    )


@require_POST
@role_required("admin")
def priority(request, pk):
    _visible(request, pk)
    return _act(
        request,
        pk,
        PriorityForm(request.POST),
        lambda d: services.set_priority_override(request.user, pk, d["value"], reason=d["reason"]),
        "Priority saved.",
    )


@require_POST
@role_required("admin")
def merge(request, pk):
    _visible(request, pk)
    target = _number(request, "target")
    try:
        services.merge(request.user, pk, target)
    except ValidationError as exc:
        messages.error(request, " ".join(exc.messages))
        return redirect("complaint_detail", pk=pk)
    messages.success(request, f"#{pk} was merged into this complaint.")
    return redirect("complaint_detail", pk=target)


@require_POST
@role_required("admin")
def split(request, pk):
    complaint = _visible(request, pk)
    form = SplitForm(request.POST, report_ids=complaint.reports.values_list("pk", flat=True))
    return _act(
        request,
        pk,
        form,
        lambda d: services.split(
            request.user,
            pk,
            d["reports"],
            title=d["title"],
            category=d["category"],
            danger=d["danger"],
        ),
        "Split into a new complaint.",
    )


# --- Staff --------------------------------------------------------------------


@role_required("staff")
def jobs(request):
    assigned = services.visible_complaints(request.user)
    return render(
        request,
        "complaints/jobs.html",
        {
            "jobs": assigned.active().by_urgency(),
            "done_count": assigned.filter(status="resolved").count(),
        },
    )


@role_required("staff")
def jobs_done(request):
    done = (
        services.visible_complaints(request.user)
        .filter(status__in=["resolved", "dismissed"])
        .with_priority()
        .order_by("-resolved_at")
    )
    return render(
        request,
        "complaints/jobs_done.html",
        {"page": Paginator(done, PAGE).get_page(request.GET.get("page"))},
    )


# --- Admin --------------------------------------------------------------------


@role_required("admin")
def queue(request):
    return render(
        request,
        "complaints/queue.html",
        _list_context(request, services.visible_complaints(request.user)),
    )


CSV_FIELDS = ["building", "block", "floor", "room"]
MAX_CSV_ROWS = 20_000


def import_locations(upload):
    """Add locations from a CSV with a building,block,floor,room header. All rows or none."""
    if upload.size > 2 * 1024 * 1024:
        raise ValidationError("The file is larger than 2 MB.")
    try:
        text = upload.read().decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValidationError("Save the file as UTF-8 CSV and try again.") from exc
    reader = csv.DictReader(io.StringIO(text))
    names = [(name or "").strip().lower() for name in reader.fieldnames or []]
    if not {"building", "room"} <= set(names):
        raise ValidationError("The first row must be: building,block,floor,room")
    reader.fieldnames = names
    rows = []
    for number, row in enumerate(reader, start=2):
        if number > MAX_CSV_ROWS:
            raise ValidationError(f"Import at most {MAX_CSV_ROWS} rows at a time.")
        location = Location(**{f: (row.get(f) or "").strip() for f in CSV_FIELDS})
        try:
            location.clean_fields()
        except ValidationError as exc:
            raise ValidationError(f"Row {number}: {' '.join(exc.messages)}") from exc
        rows.append(location)
    before = Location.objects.count()
    Location.objects.bulk_create(rows, ignore_conflicts=True, batch_size=1000)
    return Location.objects.count() - before, len(rows)


@role_required("admin")
def locations(request):
    form = LocationForm(request.POST if request.POST.get("form") == "one" else None)
    if request.method == "POST":
        if request.POST.get("form") == "csv":
            upload = request.FILES.get("file")
            try:
                if not upload:
                    raise ValidationError("Choose a CSV file.")
                added, total = import_locations(upload)
            except ValidationError as exc:
                messages.error(request, " ".join(exc.messages))
            else:
                messages.success(
                    request, f"Added {added} of {total} rows. The rest already existed."
                )
            return redirect("locations")
        if form.is_valid():
            messages.success(request, f"Added {form.save()}.")
            return redirect("locations")
    found = Location.objects.annotate(
        open_count=Count("complaints", filter=Q(complaints__status__in=Complaint.ACTIVE))
    )
    query = request.GET.get("q", "").strip()
    for word in query.split()[:6]:
        found = found.filter(
            Q(building__icontains=word)
            | Q(block__iexact=word)
            | Q(floor__iexact=word)
            | Q(room__icontains=word)
        )
    return render(
        request,
        "complaints/locations.html",
        {
            "form": form,
            "q": query,
            "page": Paginator(found, 40).get_page(request.GET.get("page")),
            "buildings": Location.objects.values_list("building", flat=True)
            .distinct()
            .order_by("building"),
        },
    )


@require_POST
@role_required("admin")
def location_toggle(request, pk):
    location = get_object_or_404(Location, pk=pk)
    location.is_active = not location.is_active
    location.save(update_fields=["is_active"])
    state = "open for new reports" if location.is_active else "hidden from new reports"
    messages.success(request, f"{location} is now {state}.")
    return redirect("locations")


@role_required("admin")
def qr_sheet(request):
    """Printable stickers. Scanning one opens the report form with the location filled in."""
    building = request.GET.get("building", "")
    cards = []
    for location in Location.objects.filter(building=building, is_active=True)[:400]:
        url = f"{settings.SITE_URL}{reverse('complaint_new')}?location={location.pk}"
        svg = segno.make(url, error="m").svg_inline(scale=4, border=1, omitsize=True)
        cards.append((location, mark_safe(svg)))  # noqa: S308 - generated by segno, not user text
    return render(request, "complaints/qr.html", {"building": building, "cards": cards})


# --- Shared -------------------------------------------------------------------


@login_required
def notifications(request):
    if request.method == "POST":
        request.user.notifications.filter(read_at__isnull=True).update(read_at=timezone.now())
        return redirect("notifications")
    items = request.user.notifications.select_related("complaint")
    return render(
        request,
        "complaints/notifications.html",
        {"page": Paginator(items, 30).get_page(request.GET.get("page"))},
    )


@login_required
def media(request, path):
    """Photos kept in the database. Cloudinary serves its own URLs."""
    if settings.USE_CLOUDINARY or not re.fullmatch(r"photos/[0-9a-f]{32}\.jpg", path):
        raise Http404
    try:
        handle = default_storage.open(path)
    except OSError as exc:
        raise Http404 from exc
    response = FileResponse(handle, content_type="image/jpeg")
    response["Cache-Control"] = "private, max-age=86400"
    return response
