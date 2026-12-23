import json
from datetime import timedelta
from io import StringIO
from unittest import mock

import cloudinary
from django.core.mail import EmailMessage
from django.core.management import CommandError, call_command
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone

from accounts.email import BrevoBackend
from accounts.models import User
from complaints import services
from complaints.management.commands.evaluate_duplicates import evaluate
from complaints.models import Complaint, StatusHistory
from complaints.similarity import similarity
from complaints.storage import CloudinaryStorage
from insights import metrics
from insights.models import DailyActivity

from .base import fast, photo, place, report, user
from .duplicate_pairs import HOLDOUT, TUNE


class SimilarityTests(SimpleTestCase):
    def test_range_symmetry_and_identity(self):
        for a, b, _ in TUNE + HOLDOUT:
            score = similarity(a, b)
            self.assertTrue(0 <= score <= 1)
            self.assertEqual(score, similarity(b, a))
            self.assertEqual(similarity(a, a), 1.0)
        self.assertEqual(similarity("", "tap"), 0.0)
        self.assertEqual(similarity("it is not", "???"), 0.0)

    def test_labelled_pairs_at_the_default_threshold(self):
        # Floors sit just under the measured values, so a regression fails the build.
        for name, pairs in (("tune", TUNE), ("holdout", HOLDOUT)):
            precision, recall, _ = evaluate(pairs, 0.6)
            with self.subTest(name):
                self.assertGreaterEqual(precision, 0.9)
                self.assertGreaterEqual(recall, 0.9)


@fast
class MetricsTests(TestCase):
    def test_empty_database_reports_no_data_instead_of_numbers(self):
        data = metrics.summary()
        for key in ("avg_resolution_hours", "staff_response_hours", "satisfaction", "reopen_rate"):
            self.assertIsNone(data[key], key)
        self.assertIsNone(data["duplicates"]["precision"])
        self.assertTrue(all(c["met"] is None for c in metrics.pilot()["checks"]))

    def test_times_and_rates(self):
        ana, sam, ada = user("ana"), user("sam", "staff"), user("ada", "admin")
        c = report(ana)
        services.assign(ada, c.pk, sam.pk)
        services.change_status(sam, c.pk, "in_progress")
        services.change_status(sam, c.pk, "resolved", notes="ok")
        services.give_feedback(ana, c.pk, rating=4)
        start = timezone.now() - timedelta(days=3)
        Complaint.objects.update(created_at=start, resolved_at=start + timedelta(hours=48))
        for hours, entry in zip((0, 2, 8, 48), StatusHistory.objects.all(), strict=True):
            StatusHistory.objects.filter(pk=entry.pk).update(
                changed_at=start + timedelta(hours=hours)
            )
        data = metrics.summary()
        self.assertEqual(data["avg_resolution_hours"], 48.0)
        self.assertEqual(data["staff_response_hours"], 6.0)
        self.assertEqual((data["satisfaction"], data["complaints_resolved"]), (4.0, 1))
        self.assertEqual(data["reports_per_complaint"], 1.0)
        services.reopen_complaint(ana, c.pk, notes="no")
        self.assertEqual(metrics.summary()["reopen_rate"], 1.0)
        self.assertEqual(sum(w["opened"] for w in metrics.weekly()), 1)

    def test_duplicate_precision_and_recall(self):
        ana, ben, ada = user("ana"), user("ben"), user("ada", "admin")
        a = report(ana)
        services.support_complaint(ben, a.pk, suggested_score=0.9)  # right
        b = report(ben, "faucet dripping", seen_ids=[a.pk])  # student says different
        self.assertEqual(metrics.duplicate_quality()["precision"], 0.5)
        services.merge(ada, b.pk, a.pk)  # an admin disagrees, so the suggestion was right
        self.assertEqual(metrics.duplicate_quality()["precision"], 1.0)
        c = report(ben, "Water on the floor")
        services.merge(ada, c.pk, a.pk)  # never suggested: missed
        quality = metrics.duplicate_quality()
        self.assertEqual((quality["correct"], quality["missed"]), (2, 1))
        self.assertEqual(quality["recall"], 0.667)

    def test_recurring_needs_three_separate_complaints(self):
        ana, ada = user("ana"), user("ada", "admin")
        for n in range(3):
            self.assertEqual(metrics.recurring(), [])
            c = report(ana)
            services.change_status(ada, c.pk, "resolved", notes=str(n))
        self.assertEqual(metrics.recurring()[0]["n"], 3)

    def test_active_users_counts_people_once(self):
        ana = user("ana")
        self.client.force_login(ana)
        self.client.get("/home/")
        self.client.get("/home/")
        self.assertEqual(DailyActivity.objects.count(), 1)
        self.assertEqual(metrics.active_users(7), 1)

    def test_pages_render_with_data(self):
        report(user("ana"))
        place("9")
        self.client.force_login(user("ada", "admin"))
        for url in ("/manage/", "/manage/analytics/", "/manage/pilot/"):
            self.assertEqual(self.client.get(url).status_code, 200)


@fast
class CommandAndIntegrationTests(TestCase):
    def run_command(self, *args, **kwargs):
        out = StringIO()
        call_command(*args, stdout=out, **kwargs)
        return out.getvalue()

    def test_ensure_admin_is_repeatable_and_never_prints_a_password(self):
        first = self.run_command("ensure_admin", email="Boss@test.invalid")
        self.assertIn("/password/", first)
        self.assertFalse(User.objects.get().has_usable_password())
        self.assertIn("/password/", self.run_command("ensure_admin", email="boss@test.invalid"))
        boss = User.objects.get()
        boss.set_password("something-long-1")
        boss.save()
        for email in ("boss@test.invalid", "other@test.invalid"):
            self.assertIn("already exists", self.run_command("ensure_admin", email=email))

    def test_demo_data_is_refused_on_a_real_site(self):
        with override_settings(DEBUG=False, DEMO_MODE=False), self.assertRaises(CommandError):
            self.run_command("seed_demo")
        with override_settings(DEBUG=False, DEMO_MODE=True):
            self.run_command("seed_demo")
        self.assertEqual(Complaint.objects.count(), 12)
        with override_settings(DEMO_MODE=True), self.assertRaises(CommandError):
            self.run_command("seed_demo")

    @override_settings(BREVO_API_KEY="k")
    def test_brevo_sends_one_private_copy_each(self):
        message = EmailMessage(
            "Hi", "Body", "App <app@x.invalid>", bcc=["a@x.invalid", "b@x.invalid"]
        )
        with mock.patch("accounts.email.urllib.request.urlopen") as urlopen:
            self.assertEqual(BrevoBackend().send_messages([message]), 1)
        payload = json.loads(urlopen.call_args[0][0].data)
        self.assertEqual(payload["sender"], {"name": "App", "email": "app@x.invalid"})
        self.assertEqual([len(v["to"]) for v in payload["messageVersions"]], [1, 1])

    def test_cloudinary_storage(self):
        storage = CloudinaryStorage()
        with mock.patch("complaints.storage.cloudinary.uploader.upload") as upload:
            self.assertEqual(storage.save("photos/abc.jpg", photo()), "photos/abc.jpg")
        self.assertEqual(upload.call_args[1]["public_id"], "campusfix/photos/abc")
        cloudinary.config(cloud_name="demo")
        self.assertRegex(
            storage.url("photos/abc.jpg"),
            r"^https://res\.cloudinary\.com/demo/.*campusfix/photos/abc\.jpg",
        )
