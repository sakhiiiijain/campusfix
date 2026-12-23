import io
import random
import secrets
import uuid
from datetime import timedelta

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from PIL import Image, ImageDraw

from accounts.models import User
from complaints import services
from complaints.models import AuditEvent, Complaint, Location, Notification, Report, StatusHistory

# (title, details, category, danger, room, days ago, supporters, ending)
PROBLEMS = [
    ("Exposed wire sparking next to the switchboard", "It sparked twice when I switched the light on.", "electrical", 5, "Common room", 0, 3, "open"),
    ("Tap leaking near the last basin", "Drips all night, the bucket fills in an hour.", "plumbing", 2, "Washroom", 9, 7, "in_progress"),
    ("Ceiling fan makes a grinding noise", "Gets louder on speed 4 and wobbles.", "electrical", 4, "204", 5, 1, "assigned"),
    ("Drain blocked in the shower area", "Water stands ankle deep after two showers.", "plumbing", 3, "Washroom", 4, 5, "open"),
    ("WiFi drops every few minutes", "Signal is full but nothing loads after 10 pm.", "network", 3, "Reading room", 6, 9, "on_hold"),
    ("Door lock is jammed", "The key turns but the bolt does not move.", "carpentry", 3, "112", 2, 0, "assigned"),
    ("Water purifier is not cooling", "Water comes out warm since the weekend.", "appliance", 2, "Corridor", 12, 6, "resolved"),
    ("Tube light flickers in the corridor", "Near the staircase, very annoying at night.", "electrical", 2, "Corridor", 16, 2, "resolved"),
    ("Flush not working in second stall", "Handle is loose and nothing happens.", "plumbing", 3, "Washroom", 21, 4, "resolved"),
    ("Window pane cracked", "Crack runs corner to corner, glass could fall.", "civil", 4, "310", 8, 0, "reopened"),
    ("Dustbins overflowing", "Not emptied for three days.", "cleaning", 2, "Corridor", 26, 3, "resolved"),
    ("Tap handle came off", "Cannot close the first tap fully.", "plumbing", 3, "Washroom", 33, 2, "resolved"),
]  # fmt: skip
NAMES = "Asha Rao,Kabir Sen,Meera Nair,Rohan Das,Ira Joshi,Dev Malik,Tara Bose,Neil Shah,Zoya Khan,Arjun Pillai,Leela Menon,Vikram Rathi".split(",")  # noqa: E501  # fmt: skip


def picture(seed, good=False):
    """A plain drawn picture, clearly not a real photo."""
    rng = random.Random(seed)
    image = Image.new("RGB", (900, 700), (214, 222, 230) if good else (196, 204, 212))
    draw = ImageDraw.Draw(image)
    for x in range(0, 900, 100):
        draw.line([(x, 0), (x, 700)], fill=(235, 239, 243), width=4)
    for y in range(0, 700, 100):
        draw.line([(0, y), (900, y)], fill=(235, 239, 243), width=4)
    draw.rounded_rectangle([330, 180, 570, 520], 40, fill=(34, 50, 74))
    if good:
        draw.line([(380, 350), (435, 410), (525, 280)], fill=(255, 199, 46), width=26)
    else:
        for _ in range(6):
            x, y = rng.randint(250, 650), rng.randint(420, 640)
            draw.ellipse([x, y, x + 34, y + 50], fill=(28, 79, 184))
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=80)
    return ContentFile(buffer.getvalue(), name="demo.jpg")


class Command(BaseCommand):
    help = "Fill an empty database with made-up people, places and complaints."

    def add_arguments(self, parser):
        parser.add_argument("--password", help="Password for every demo account (default: random)")

    @transaction.atomic
    def handle(self, *args, password=None, **options):
        if not (settings.DEBUG or settings.DEMO_MODE):
            raise CommandError("Refusing to add fake data here. Set DEMO_MODE=1 on a demo site.")
        if Complaint.objects.exists() or User.objects.exists():
            raise CommandError("The database is not empty. Demo data is only for a fresh one.")
        settings.EMAIL_BACKEND = "django.core.mail.backends.dummy.EmailBackend"  # fake addresses
        password = password or secrets.token_urlsafe(9)

        for building in ("North Hostel", "South Hostel"):
            for block in "AB":
                for floor in "123":
                    rooms = [f"{floor}{n:02d}" for n in range(1, 13)] + ["Washroom", "Corridor"]
                    for room in rooms:
                        Location.objects.create(
                            building=building, block=block, floor=floor, room=room
                        )
        for room in ("Reading room", "Common room"):
            Location.objects.create(building="North Hostel", block="A", floor="1", room=room)
        Location.objects.create(building="Lecture Hall", floor="1", room="LT-1")

        def person(name, email, role="student", trade=""):
            return User.objects.create_user(
                email, password, name=name, role=role, trade=trade, email_verified=True
            )

        admin = person("Demo Admin", "admin@demo.invalid", "admin")
        plumber = person("Suresh (demo)", "staff@demo.invalid", "staff", "Plumber")
        electrician = person("Imran (demo)", "electric@demo.invalid", "staff", "Electrician")
        students = [person("Demo Student", "student@demo.invalid")] + [
            person(name, f"{name.split()[0].lower()}@demo.invalid") for name in NAMES
        ]

        now = timezone.now()
        for index, problem in enumerate(PROBLEMS):
            title, details, category, danger, room, days, supporters, ending = problem
            place = Location.objects.filter(room=room).order_by("id").first()
            author = students[index % 3 * 4 % len(students)]
            complaint, _ = services.submit_complaint(
                author,
                location_id=place.pk,
                category=category,
                title=title,
                description=details,
                danger=danger,
                photos=[picture(index)] if index % 2 else [],
                submission_key=uuid.uuid4(),
                seen_ids=list(Complaint.objects.values_list("id", flat=True)),
            )
            others = [s for s in students if s != author]
            for student in others[:supporters]:
                services.support_complaint(student, complaint.pk)
            worker = plumber if category in {"plumbing", "appliance", "cleaning"} else electrician
            if ending != "open":
                services.assign(admin, complaint.pk, worker.pk)
            if ending in {"in_progress", "on_hold", "resolved", "reopened"}:
                services.change_status(worker, complaint.pk, "in_progress")
            if ending == "on_hold":
                services.change_status(
                    worker, complaint.pk, "on_hold", notes="Replacement router ordered."
                )
            if ending in {"resolved", "reopened"}:
                services.change_status(
                    worker,
                    complaint.pk,
                    "resolved",
                    notes="Replaced the faulty part and tested it.",
                    photos=[picture(index, good=True)],
                )
                self._age(complaint, now - timedelta(days=days))
                complaint.refresh_from_db()
                if index % 3:
                    services.give_feedback(author, complaint.pk, rating=5 - index % 2)
            if ending == "reopened":
                Complaint.objects.filter(pk=complaint.pk).update(resolved_at=now)
                services.reopen_complaint(author, complaint.pk, notes="The new pane is loose.")
            self._age(complaint, now - timedelta(days=days))
        # Nothing has been read in months of backdated activity, so keep the bell quiet.
        Notification.objects.filter(complaint__status="resolved").update(read_at=now)

        self.stdout.write(self.style.SUCCESS("Demo data added. Log in with:"))
        for email in ("student", "staff", "admin"):
            self.stdout.write(f"  {email}@demo.invalid  {password}")

    def _age(self, complaint, start):
        """Spread one complaint's events over time, starting `start`."""
        steps = [0, 5, 20, 44, 50]
        for hours, entry in zip(steps, complaint.history.all(), strict=False):
            at = min(start + timedelta(hours=hours), timezone.now())
            StatusHistory.objects.filter(pk=entry.pk).update(changed_at=at)
            if entry.new_status == "resolved":
                Complaint.objects.filter(pk=complaint.pk, status="resolved").update(resolved_at=at)
        Complaint.objects.filter(pk=complaint.pk).update(created_at=start, waiting_since=start)
        for hours, report in enumerate(complaint.reports.all()):
            at = min(start + timedelta(hours=hours * 3), timezone.now())
            Report.objects.filter(pk=report.pk).update(created_at=at)
        AuditEvent.objects.filter(complaint=complaint).update(created_at=start + timedelta(hours=5))
