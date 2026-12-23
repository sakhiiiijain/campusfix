import re
import uuid
from unittest import mock

from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from accounts.models import User
from complaints import services
from complaints.models import Complaint, DuplicateSuggestion, Location, Photo

from .base import PASSWORD, fast, photo, place, report, user


@fast
class AccountTests(TestCase):
    def register(self, **extra):
        data = {"name": "New Person", "email": "New@Test.invalid", "password": PASSWORD}
        return self.client.post(reverse("register"), data | extra)

    def test_registration_always_makes_a_student(self):
        self.assertRedirects(self.register(role="admin", is_active="0"), reverse("home"))
        person = User.objects.get()
        self.assertEqual((person.role, person.email), ("student", "new@test.invalid"))
        self.assertNotIn(PASSWORD, person.password)

    def test_weak_password_and_reused_email_are_refused(self):
        self.assertContains(self.register(password="password"), "too common")
        user("ana")
        self.assertContains(self.register(email="ANA@test.invalid"), "already exists")

    @override_settings(ALLOWED_EMAIL_DOMAINS=["campus.example"])
    def test_domain_allowlist(self):
        for bad in ("x@other.example", "x@evilcampus.example", "x@campus.example.evil.example"):
            self.assertContains(self.register(email=bad), "Use your campus email")
        self.assertEqual(self.register(email="x@campus.example").status_code, 302)

    @override_settings(REQUIRE_EMAIL_VERIFICATION=True)
    def test_email_verification(self):
        self.register()
        link = re.search(r"http\S+/verify/\S+", mail.outbox[0].body)[0]
        self.client.get(link[:-4] + "xxx/")
        self.assertFalse(User.objects.get().email_verified)
        self.client.get(link)
        self.assertTrue(User.objects.get().email_verified)

    def test_login_is_locked_after_repeated_failures(self):
        user("ana")
        data = {"username": "ana@test.invalid", "password": "wrong"}
        for _ in range(8):
            self.client.post(reverse("login"), data)
        response = self.client.post(reverse("login"), data | {"password": PASSWORD})
        self.assertContains(response, "Too many attempts")

    def test_closed_account_is_anonymised_and_locked_out(self):
        ana = user("ana")
        complaint = report(ana)
        self.client.force_login(ana)
        self.client.post(reverse("account"), {"password": "wrong"})
        ana.refresh_from_db()
        self.assertTrue(ana.is_active)
        self.client.post(reverse("account"), {"password": PASSWORD})
        ana.refresh_from_db()
        self.assertEqual((ana.name, ana.is_active), ("Former student", False))
        self.assertNotIn("ana@", ana.email)
        self.assertEqual(complaint.reports.count(), 1)

    def test_invited_staff_choose_their_own_password(self):
        self.client.force_login(user("ada", "admin"))
        response = self.client.post(
            reverse("users"),
            {"name": "Sam", "email": "sam@test.invalid", "role": "staff", "trade": "Plumber"},
        )
        path = response.context["link"].split("localhost:8000")[-1]
        self.client.logout()
        page = self.client.get(path, follow=True)
        self.client.post(
            page.redirect_chain[-1][0], {"new_password1": PASSWORD, "new_password2": PASSWORD}
        )
        self.assertTrue(self.client.login(username="sam@test.invalid", password=PASSWORD))
        self.assertContains(self.client.get(path, follow=True), "no longer works")

    def test_last_admin_and_busy_staff_are_protected(self):
        ada, sam = user("ada", "admin"), user("sam", "staff")
        services.assign(ada, report(user("ana")).pk, sam.pk)
        self.client.force_login(ada)
        edit = {"role": "student", "trade": ""}
        page = self.client.post(reverse("user_edit", args=[ada.pk]), edit | {"is_active": "on"})
        self.assertContains(page, "last active admin")
        page = self.client.post(reverse("user_edit", args=[sam.pk]), edit)
        self.assertContains(page, "open jobs first")


@fast
class PermissionTests(TestCase):
    """Every page and action, for every role, straight at the URL."""

    @classmethod
    def setUpTestData(cls):
        cls.people = {
            "student": user("ana"),
            "staff": user("sam", "staff"),
            "admin": user("ada", "admin"),
        }
        cls.c = report(cls.people["student"])
        cls.where = place()

    PAGES = {
        "home": {"student", "staff", "admin"},
        "notifications": {"student", "staff", "admin"},
        "account": {"student", "staff", "admin"},
        "board": {"student"},
        "complaint_new": {"student"},
        "jobs": {"staff"},
        "jobs_done": {"staff"},
        "manage": {"admin"},
        "queue": {"admin"},
        "analytics": {"admin"},
        "pilot": {"admin"},
        "users": {"admin"},
        "locations": {"admin"},
        "qr_sheet": {"admin"},
    }
    ACTIONS = {
        "support": {"student"},
        "reopen": {"student"},
        "feedback": {"student"},
        "change_status": {"admin"},  # staff get 404: the job is not theirs
        "assign": {"admin"},
        "danger": {"admin"},
        "priority": {"admin"},
        "merge": {"admin"},
        "split": {"admin"},
    }

    def test_pages(self):
        for name, allowed in self.PAGES.items():
            self.client.logout()
            self.assertIn("/login/", self.client.get(reverse(name)).headers["Location"])
            for role, person in self.people.items():
                with self.subTest(page=name, role=role):
                    self.client.force_login(person)
                    code = self.client.get(reverse(name)).status_code
                    self.assertIn(code, {200, 302} if role in allowed else {403})

    def test_actions(self):
        for name, allowed in self.ACTIONS.items():
            url = reverse(name, args=[self.c.pk])
            self.client.logout()
            self.assertIn("/login/", self.client.post(url).headers["Location"])
            for role, person in self.people.items():
                with self.subTest(action=name, role=role):
                    self.client.force_login(person)
                    code = self.client.post(url).status_code
                    self.assertIn(code, {302} if role in allowed else {403, 404})
                    self.assertEqual(self.client.get(url).status_code, 405)

    def test_staff_see_only_their_own_jobs(self):
        self.client.force_login(self.people["staff"])
        url = reverse("complaint_detail", args=[self.c.pk])
        self.assertEqual(self.client.get(url).status_code, 404)
        services.assign(self.people["admin"], self.c.pk, self.people["staff"].pk)
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_students_do_not_see_who_reported(self):
        self.client.force_login(user("ben"))
        page = self.client.get(reverse("complaint_detail", args=[self.c.pk]))
        self.assertNotContains(page, "Ana")
        self.assertContains(page, "A student")

    def test_students_see_the_trade_not_the_staff_name(self):
        zed = user("zed", "staff", trade="Plumber")
        services.assign(self.people["admin"], self.c.pk, zed.pk)
        self.client.force_login(self.people["student"])
        page = self.client.get(reverse("complaint_detail", args=[self.c.pk]))
        self.assertNotContains(page, "Zed")
        self.assertContains(page, "Plumber")

    def test_user_text_is_escaped(self):
        c = report(self.people["student"], "<script>alert(1)</script>", category="other")
        self.client.force_login(self.people["admin"])
        page = self.client.get(reverse("complaint_detail", args=[c.pk]))
        self.assertNotContains(page, "<script>alert(1)")

    def test_front_page_opens_when_logged_in(self):
        for who, label in (
            ("student", "my reports"),
            ("staff", "my jobs"),
            ("admin", "the dashboard"),
        ):
            self.client.force_login(self.people[who])
            page = self.client.get(reverse("landing"))
            self.assertContains(page, f"Open {label}")
            self.assertNotContains(page, reverse("register"))

    def test_dashboard_pins_open_complaints(self):
        self.client.force_login(self.people["admin"])
        page = self.client.get(reverse("manage"))
        self.assertContains(page, "1 thing to fix")
        self.assertContains(page, 'class="pin ')

    def test_security_headers_and_csrf(self):
        page = self.client.get(reverse("landing"))
        self.assertIn("default-src 'self'", page.headers["Content-Security-Policy"])
        self.assertEqual(page.headers["X-Frame-Options"], "DENY")
        strict = self.client_class(enforce_csrf_checks=True)
        strict.force_login(self.people["admin"])
        response = strict.post(reverse("assign", args=[self.c.pk]), {"staff": 1})
        self.assertEqual(response.status_code, 403)


@fast
class ReportFormTests(TestCase):
    def setUp(self):
        self.ana = user("ana")
        self.client.force_login(self.ana)

    def send(self, **extra):
        data = {
            "location": place().pk,
            "category": "plumbing",
            "title": "Tap leaking in washroom",
            "description": "Since Monday",
            "danger": "2",
            "submission_key": uuid.uuid4(),
        }
        return self.client.post(reverse("complaint_new"), data | extra)

    def test_report_with_photos_strips_metadata_and_shrinks(self):
        exif = Image.Exif()
        exif[0x010F] = "SecretPhoneMaker"
        big = photo(size=(3000, 2000), exif=exif)
        self.send(photos=[big, photo("b.png", "PNG")])
        complaint = Complaint.objects.get()
        photos = Photo.objects.filter(report__complaint=complaint)
        self.assertEqual(photos.count(), 2)
        stored = photos[0].image
        self.assertNotIn("leak", stored.name)
        with stored.open() as handle:
            data = handle.read()
        self.assertNotIn(b"SecretPhoneMaker", data)
        self.assertLessEqual(max(stored.width, stored.height), 1600)
        page = self.client.get(stored.url)
        self.assertEqual((page.status_code, page.headers["Content-Type"]), (200, "image/jpeg"))
        self.client.logout()
        self.assertEqual(self.client.get(stored.url).status_code, 302)

    def test_bad_uploads_are_refused(self):
        fake = SimpleUploadedFile("x.jpg", b"<svg onload=alert(1)>", content_type="image/jpeg")
        gif = photo("x.gif", "GIF")
        with override_settings(MAX_PHOTO_BYTES=100):
            self.assertContains(self.send(photos=[photo()]), "larger than")
        self.assertContains(self.send(photos=[fake]), "not a JPEG, PNG or WebP")
        self.assertContains(self.send(photos=[gif]), "not a JPEG, PNG or WebP")
        self.assertContains(self.send(photos=[photo() for _ in range(5)]), "at most 4")
        self.assertEqual(Complaint.objects.count(), 0)

    def test_media_view_cannot_leave_the_photo_folder(self):
        for path in ("photos/../../.env", "../config/settings.py", "photos/none.jpg"):
            self.assertEqual(self.client.get("/media/" + path).status_code, 404)

    def test_duplicate_is_shown_then_confirmed_as_same(self):
        first = report(user("ben"))
        response = self.send()
        self.assertContains(response, "Is it one of these?", status_code=409)
        self.assertEqual(Complaint.objects.count(), 1)
        self.client.post(
            reverse("support", args=[first.pk]),
            {"title": "Tap leaking in washroom", "description": "Me", "from_suggestion": "1"},
        )
        self.assertEqual(first.reports.count(), 2)
        self.assertEqual(DuplicateSuggestion.objects.get().decision, "same")

    def test_duplicate_can_be_declared_different(self):
        first = report(user("ben"))
        self.assertEqual(self.send(seen=[first.pk]).status_code, 302)
        self.assertEqual(Complaint.objects.count(), 2)

    def test_live_check(self):
        data = {"location": place().pk, "category": "plumbing", "title": "faucet dripping"}
        url = reverse("check_duplicates")
        self.assertEqual(self.client.post(url, data).status_code, 204)
        report(user("ben"))
        self.assertContains(self.client.post(url, data), "Tap leaking in washroom")

    def test_missing_fields_and_hidden_places(self):
        place().__class__.objects.update(is_active=False)
        self.assertContains(self.send(), "Choose a location from the list")
        self.assertContains(self.send(title="Tap"), "at least 5")
        self.assertEqual(Complaint.objects.count(), 0)


@fast
class ListAndAdminTests(TestCase):
    def setUp(self):
        self.ana, self.admin = user("ana"), user("ada", "admin")
        self.tap = report(self.ana)
        self.fan = report(user("ben"), "Fan is dead", category="electrical", danger=4)

    def found(self, url="board", **params):
        return list(self.client.get(reverse(url), params).context["page"])

    def test_search_and_filters(self):
        self.client.force_login(self.ana)
        self.assertEqual(self.found(), [self.fan, self.tap])
        self.assertEqual(self.found(q="tap"), [self.tap])
        self.assertEqual(self.found(q=f"#{self.fan.pk}"), [self.fan])
        self.assertEqual(self.found(category="electrical"), [self.fan])
        self.assertEqual(self.found(mine="1"), [self.tap])
        self.assertEqual(self.found(q="yesterday", danger="4"), [self.fan])
        self.assertEqual(self.found(status="resolved"), [])
        self.assertEqual(len(self.found(status="nonsense", sort="x", danger="9", page="99")), 2)

    def test_search_does_not_disturb_the_score(self):
        for n in range(3):
            services.support_complaint(user(f"s{n}"), self.tap.pk, description="tap tap")
        self.client.force_login(self.ana)
        self.assertEqual(self.found(q="tap")[0].unique_reports, 4)
        self.assertEqual(self.found(mine="1")[0].unique_reports, 4)

    def test_list_uses_a_fixed_number_of_queries(self):
        self.client.force_login(self.ana)
        url = reverse("board")
        self.client.get(url)
        with self.assertNumQueries(6):
            self.client.get(url)
        for n in range(6):
            report(user(f"r{n}"), location=place(f"X{n}").pk)
        with self.assertNumQueries(6):
            self.client.get(url)

    def test_location_import(self):
        self.client.force_login(self.admin)

        def load(text):
            upload = SimpleUploadedFile("places.csv", text.encode())
            return self.client.post(
                reverse("locations"), {"form": "csv", "file": upload}, follow=True
            )

        self.assertContains(
            load("building,block,floor,room\nTest Hostel,A,1,101\nNew,B,2,7\n"), "Added 1 of 2"
        )
        self.assertContains(load("building,room\nOk,1\n,2\n"), "Row 3")
        self.assertFalse(Location.objects.filter(building="Ok").exists())
        self.assertContains(load("name\nx\n"), "first row must be")

    def test_qr_sheet_links_to_a_prefilled_form(self):
        self.client.force_login(self.admin)
        page = self.client.get(reverse("qr_sheet"), {"building": "Test Hostel"})
        self.assertContains(page, "<svg")
        self.client.force_login(self.ana)
        page = self.client.get(reverse("complaint_new"), {"location": place().pk})
        self.assertContains(page, f'name="location" value="{place().pk}"')

    def test_admin_actions_through_the_page(self):
        self.client.force_login(self.admin)
        sam = user("sam", "staff")

        def post(name, pk, **data):
            return self.client.post(reverse(name, args=[pk]), data, follow=True)

        self.assertContains(post("assign", self.tap.pk, staff=sam.pk), "Assigned.")
        self.assertContains(post("danger", self.tap.pk, danger=5), "Emergency.")
        self.assertContains(post("priority", self.tap.pk, value=90, reason="x"), "Set by an admin")
        self.assertContains(post("merge", self.fan.pk, target=self.tap.pk), "was merged")
        rid = self.tap.reports.last().pk
        page = post(
            "split", self.tap.pk, reports=[rid], title="Fan again", category="other", danger=1
        )
        self.assertContains(page, "Split into")
        self.assertContains(self.client.get(reverse("manage")), "Emergency queue")

    def test_mail_failure_does_not_break_the_request(self):
        self.client.force_login(self.admin)
        with (
            mock.patch("complaints.notify.EmailMessage.send", side_effect=OSError),
            self.assertLogs("complaints.notify", "ERROR"),
            self.captureOnCommitCallbacks(execute=True),
        ):
            services.change_status(self.admin, self.tap.pk, "resolved", notes="ok")
        self.tap.refresh_from_db()
        self.assertEqual(self.tap.status, "resolved")

    def test_reporter_addresses_are_hidden_from_each_other(self):
        services.support_complaint(user("cat"), self.tap.pk)
        with self.captureOnCommitCallbacks(execute=True):
            services.change_status(self.admin, self.tap.pk, "resolved", notes="ok")
        self.assertEqual(mail.outbox[0].to, [])
        self.assertEqual(len(mail.outbox[0].bcc), 2)
