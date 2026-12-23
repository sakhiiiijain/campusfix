import io
import tempfile
import uuid

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image

from accounts.models import User
from complaints import services
from complaints.models import Location

PASSWORD = "correct-horse-battery"
MEDIA = tempfile.mkdtemp(prefix="campusfix-test-")
fast = override_settings(
    MEDIA_ROOT=MEDIA,
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
    REQUIRE_EMAIL_VERIFICATION=False,
    ALLOWED_EMAIL_DOMAINS=[],
    MAX_REPORTS_PER_HOUR=10,
    DUPLICATE_THRESHOLD=0.6,
)


def user(email, role="student", **extra):
    return User.objects.create_user(
        f"{email}@test.invalid", PASSWORD, name=email.title(), role=role, **extra
    )


def place(room="101", **extra):
    values = {"building": "Test Hostel", "block": "A", "floor": "1", "room": room} | extra
    return Location.objects.get_or_create(**values)[0]


def report(who, title="Tap leaking in washroom", **extra):
    values = {
        "location_id": extra.pop("location", None) or place().pk,
        "category": "plumbing",
        "title": title,
        "description": "It started yesterday.",
        "danger": 2,
        "submission_key": uuid.uuid4(),
    } | extra
    return services.submit_complaint(who, **values)[0]


def photo(name="leak.jpg", fmt="JPEG", size=(80, 60), **save):
    buffer = io.BytesIO()
    Image.new("RGB", size, (30, 90, 200)).save(buffer, fmt, **save)
    return SimpleUploadedFile(name, buffer.getvalue(), content_type=f"image/{fmt.lower()}")
