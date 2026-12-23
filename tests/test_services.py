import threading
import uuid
from datetime import timedelta

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, connection, transaction
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone

from complaints import services
from complaints.models import (
    Complaint,
    DuplicateSuggestion,
    Notification,
    Photo,
    Report,
    StatusHistory,
)

from .base import fast, photo, place, report, user


@fast
class ReportingTests(TestCase):
    def setUp(self):
        self.ana, self.ben = user("ana"), user("ben")
        self.staff, self.admin = user("sam", "staff"), user("ada", "admin")

    def test_ten_students_one_tap_is_one_complaint_and_ten_reports(self):
        complaint = report(self.ana)
        for n in range(9):
            services.support_complaint(user(f"s{n}"), complaint.pk)
        self.assertEqual(Complaint.objects.count(), 1)
        self.assertEqual(Report.objects.count(), 10)

    def test_supporting_twice_counts_once(self):
        complaint = report(self.ana)
        _, first = services.support_complaint(self.ben, complaint.pk)
        _, second = services.support_complaint(self.ben, complaint.pk)
        self.assertEqual((first, second), (True, False))
        self.assertEqual(complaint.reports.filter(user=self.ben).count(), 1)

    def test_the_author_cannot_add_a_second_report(self):
        complaint = report(self.ana)
        self.assertFalse(services.support_complaint(self.ana, complaint.pk)[1])
        self.assertEqual(complaint.reports.count(), 1)

    def test_database_itself_refuses_a_second_report(self):
        complaint = report(self.ana)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Report.objects.create(complaint=complaint, user=self.ana)

    def test_first_status_is_recorded(self):
        entry = report(self.ana).history.get()
        self.assertEqual((entry.old_status, entry.new_status), ("", "open"))
        self.assertEqual(entry.changed_by, self.ana)

    def test_similar_report_is_suggested_not_created_and_not_merged(self):
        first = report(self.ana)
        with self.assertRaises(services.PossibleDuplicates) as caught:
            report(self.ben, "faucet dripping")
        self.assertEqual([c for c, _ in caught.exception.matches], [first])
        self.assertEqual((Complaint.objects.count(), Report.objects.count()), (1, 1))

    def test_student_can_say_it_is_different(self):
        first = report(self.ana)
        second = report(self.ben, "faucet dripping", seen_ids=[first.pk])
        self.assertNotEqual(first, second)
        logged = DuplicateSuggestion.objects.get()
        self.assertEqual((logged.decision, logged.created_complaint), ("different", second))

    def test_other_room_category_or_closed_complaints_are_not_suggested(self):
        first = report(self.ana)
        report(self.ben, location=place("102").pk)
        report(self.ben, category="other")
        services.change_status(self.admin, first.pk, "resolved", notes="Done")
        report(self.ben)
        self.assertEqual(Complaint.objects.count(), 4)

    def test_repeated_submission_key_returns_the_same_complaint(self):
        key = uuid.uuid4()
        self.assertEqual(report(self.ana, submission_key=key), report(self.ana, submission_key=key))
        with self.assertRaises(ValidationError):
            report(self.ben, submission_key=key)

    def test_only_students_report(self):
        for person in (self.staff, self.admin):
            with self.assertRaises(PermissionDenied):
                report(person)

    @override_settings(REQUIRE_EMAIL_VERIFICATION=True)
    def test_unverified_students_cannot_report_when_verification_is_on(self):
        with self.assertRaises(PermissionDenied):
            report(self.ana)
        self.ana.email_verified = True
        self.ana.save()
        report(self.ana)

    @override_settings(MAX_REPORTS_PER_HOUR=2)
    def test_hourly_limit(self):
        report(self.ana)
        report(self.ana, "Broken chair in corner", category="carpentry")
        with self.assertRaises(ValidationError):
            report(self.ana, "Dead router near door", category="network")

    def test_closed_complaint_cannot_be_supported(self):
        complaint = report(self.ana)
        services.change_status(self.admin, complaint.pk, "dismissed", notes="Not ours")
        with self.assertRaises(ValidationError):
            services.support_complaint(self.ben, complaint.pk)

    def test_photo_must_have_exactly_one_owner(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Photo.objects.create(image="x.jpg")


@fast
class StatusTests(TestCase):
    def setUp(self):
        self.ana, self.ben = user("ana"), user("ben")
        self.staff, self.other = user("sam", "staff"), user("sid", "staff")
        self.admin = user("ada", "admin")
        self.c = report(self.ana)

    def to_resolved(self):
        services.assign(self.admin, self.c.pk, self.staff.pk)
        services.change_status(self.staff, self.c.pk, "in_progress")
        services.change_status(
            self.staff, self.c.pk, "resolved", notes="New washer", photos=[photo()]
        )

    def test_full_workflow_writes_history(self):
        self.to_resolved()
        services.reopen_complaint(self.ana, self.c.pk, notes="Still leaking")
        self.assertEqual(
            list(self.c.history.values_list("old_status", "new_status")),
            [
                ("", "open"),
                ("open", "assigned"),
                ("assigned", "in_progress"),
                ("in_progress", "resolved"),
                ("resolved", "reopened"),
            ],
        )
        self.c.refresh_from_db()
        self.assertEqual(self.c.assigned_to, self.staff)
        self.assertIsNone(self.c.resolved_at)

    def test_only_the_assigned_staff_member_can_update(self):
        services.assign(self.admin, self.c.pk, self.staff.pk)
        for person in (self.other, self.ana):
            with self.assertRaises(PermissionDenied):
                services.change_status(person, self.c.pk, "in_progress")

    def test_illegal_transitions_and_missing_notes_change_nothing(self):
        services.assign(self.admin, self.c.pk, self.staff.pk)
        for status, notes in [
            ("merged", "x"),
            ("open", "x"),
            ("dismissed", "x"),
            ("resolved", " "),
        ]:
            with self.assertRaises(ValidationError):
                services.change_status(self.staff, self.c.pk, status, notes=notes)
        self.c.refresh_from_db()
        self.assertEqual(self.c.status, "assigned")
        self.assertEqual(self.c.history.count(), 2)

    def test_only_a_reporter_reopens_and_only_in_the_window(self):
        self.to_resolved()
        with self.assertRaises(PermissionDenied):
            services.reopen_complaint(self.ben, self.c.pk, notes="hm")
        with self.assertRaises(ValidationError):
            services.reopen_complaint(self.ana, self.c.pk, notes="  ")
        Complaint.objects.update(resolved_at=timezone.now() - timedelta(days=15))
        with self.assertRaises(ValidationError):
            services.reopen_complaint(self.ana, self.c.pk, notes="Still leaking")

    def test_reassigning_moves_the_job(self):
        services.assign(self.admin, self.c.pk, self.staff.pk)
        services.assign(self.admin, self.c.pk, self.other.pk)
        self.assertFalse(services.visible_complaints(self.staff).exists())
        self.assertTrue(services.visible_complaints(self.other).exists())
        self.assertEqual(self.c.events.count(), 2)

    def test_assignee_must_be_active_staff(self):
        self.other.is_active = False
        self.other.save()
        for person in (self.ana, self.admin, self.other):
            with self.assertRaises(ValidationError):
                services.assign(self.admin, self.c.pk, person.pk)

    def test_admin_functions_refuse_everyone_else(self):
        for person in (self.ana, self.staff):
            for call in (
                lambda p: services.assign(p, self.c.pk, self.staff.pk),
                lambda p: services.set_danger(p, self.c.pk, 5),
                lambda p: services.set_priority_override(p, self.c.pk, 99, reason="x"),
                lambda p: services.merge(p, self.c.pk, 1),
                lambda p: services.split(p, self.c.pk, [1], title="x", category="other", danger=1),
            ):
                with self.assertRaises(PermissionDenied):
                    call(person)

    def test_feedback_is_one_per_reporter_and_only_when_resolved(self):
        with self.assertRaises(ValidationError):
            services.give_feedback(self.ana, self.c.pk, rating=5)
        self.to_resolved()
        services.give_feedback(self.ana, self.c.pk, rating=5)
        services.give_feedback(self.ana, self.c.pk, rating=2)
        self.assertEqual(self.c.feedback.get().rating, 2)
        with self.assertRaises(PermissionDenied):
            services.give_feedback(self.ben, self.c.pk, rating=1)

    def test_people_are_notified(self):
        self.to_resolved()
        self.assertTrue(Notification.objects.filter(user=self.staff, text__contains="New job"))
        self.assertTrue(Notification.objects.filter(user=self.ana, text__contains="resolved"))
        self.assertFalse(Notification.objects.filter(user=self.ben))


@fast
class PriorityTests(TestCase):
    def setUp(self):
        self.ana, self.admin = user("ana"), user("ada", "admin")

    def score(self, complaint):
        return Complaint.objects.with_priority().get(pk=complaint.pk)

    def test_formula(self):
        c = report(self.ana, danger=3)
        for n in range(4):
            services.support_complaint(user(f"s{n}"), c.pk)
        Complaint.objects.update(waiting_since=timezone.now() - timedelta(days=6, hours=20))
        row = self.score(c)
        self.assertEqual((row.unique_reports, row.days_waiting), (5, 6))
        self.assertEqual(row.score, 3 * 10 + 5 * 2 + 6 * 2)

    def test_days_stop_counting_when_resolved(self):
        c = report(self.ana)
        now = timezone.now()
        Complaint.objects.update(
            status="resolved",
            waiting_since=now - timedelta(days=30),
            resolved_at=now - timedelta(days=27, hours=1),
        )
        self.assertEqual(self.score(c).days_waiting, 2)

    def test_repeat_clicks_do_not_raise_the_score(self):
        c = report(self.ana)
        before = self.score(c).score
        for _ in range(5):
            services.support_complaint(self.ana, c.pk)
        self.assertEqual(self.score(c).score, before)

    def test_override_is_used_shown_logged_and_removable(self):
        c = report(self.ana)
        with self.assertRaises(ValidationError):
            services.set_priority_override(self.admin, c.pk, 200)
        services.set_priority_override(self.admin, c.pk, 200, reason="VIP visit")
        row = self.score(c)
        self.assertEqual((row.score, row.base_score), (200, 22))
        self.assertIn("VIP visit", c.events.get().detail)
        services.set_priority_override(self.admin, c.pk, None)
        self.assertEqual(self.score(c).score, 22)

    def test_open_emergencies_lead_and_closed_complaints_trail(self):
        fire = report(self.ana, "Sparks from the socket", category="electrical", danger=5)
        popular = report(self.ana)
        closed = report(self.ana, "Broken chair leg here", category="carpentry", danger=4)
        services.set_priority_override(self.admin, popular.pk, 300, reason="x")
        services.set_priority_override(self.admin, closed.pk, 900, reason="x")
        services.change_status(self.admin, closed.pk, "resolved", notes="x")
        self.assertEqual(list(Complaint.objects.by_urgency()), [fire, popular, closed])

    def test_order_and_emergency_queue(self):
        low = report(self.ana, danger=1)
        high = report(self.ana, "Broken chair leg here", category="carpentry", danger=4)
        fire = report(self.ana, "Sparks from the socket", category="electrical", danger=5)
        self.assertEqual(list(Complaint.objects.by_urgency()), [fire, high, low])
        self.assertEqual(list(Complaint.objects.emergencies()), [fire])
        self.assertTrue(Notification.objects.filter(user=self.admin, complaint=fire).exists())
        services.set_danger(self.admin, fire.pk, 2, reason="Checked")
        self.assertFalse(Complaint.objects.emergencies().exists())


@fast
class MergeSplitTests(TestCase):
    def setUp(self):
        self.ana, self.ben, self.cat = user("ana"), user("ben"), user("cat")
        self.admin = user("ada", "admin")
        self.keep = report(self.ana)
        self.dup = report(self.ben, "Water on the floor", danger=4)
        services.support_complaint(self.cat, self.dup.pk)
        services.support_complaint(self.ana, self.dup.pk)

    def test_merge_moves_reports_without_double_counting(self):
        services.merge(self.admin, self.dup.pk, self.keep.pk)
        self.dup.refresh_from_db()
        self.keep.refresh_from_db()
        self.assertEqual((self.dup.status, self.dup.merged_into), ("merged", self.keep))
        self.assertEqual({r.user for r in self.keep.reports.all()}, {self.ana, self.ben, self.cat})
        self.assertEqual([r.user for r in self.dup.reports.all()], [self.ana])  # kept, not lost
        self.assertEqual(self.keep.danger, 4)
        self.assertEqual(Report.objects.count(), 4)

    def test_chained_merges_point_at_the_final_complaint(self):
        last = report(self.ana, "Basin pipe burst", seen_ids=[self.keep.pk])
        services.merge(self.admin, self.dup.pk, self.keep.pk)
        services.merge(self.admin, self.keep.pk, last.pk)
        self.dup.refresh_from_db()
        self.assertEqual(self.dup.merged_into, last)

    def test_bad_merges_are_refused(self):
        with self.assertRaises(ValidationError):
            services.merge(self.admin, self.keep.pk, self.keep.pk)
        with self.assertRaises(ValidationError):
            services.merge(self.admin, self.keep.pk, 999999)
        services.merge(self.admin, self.dup.pk, self.keep.pk)
        with self.assertRaises(ValidationError):
            services.merge(self.admin, self.dup.pk, self.keep.pk)

    def split(self, reports, source=None):
        return services.split(
            self.admin,
            (source or self.dup).pk,
            [r.pk for r in reports],
            title="Separate problem",
            category="civil",
            danger=3,
        )

    def test_split_moves_only_the_chosen_reports(self):
        chosen = self.dup.reports.get(user=self.cat)
        new = self.split([chosen])
        self.assertEqual([r.user for r in new.reports.all()], [self.cat])
        self.assertEqual(self.dup.reports.count(), 2)
        self.assertEqual(new.waiting_since, chosen.created_at)
        self.assertEqual(new.history.get().notes, f"Split from #{self.dup.pk}")

    def test_bad_splits_are_refused(self):
        for reports in (
            list(self.dup.reports.all()),  # would leave nothing behind
            list(self.keep.reports.all()),  # belongs to another complaint
            [],
        ):
            with self.assertRaises(ValidationError):
                self.split(reports)


@fast
class ConcurrencyTests(TransactionTestCase):
    """Real threads on real connections. TestCase would hide these races in one transaction."""

    def race(self, *calls):
        barrier = threading.Barrier(len(calls))
        results = [None] * len(calls)

        def run(index, call):
            barrier.wait()
            try:
                results[index] = call()
            except Exception as exc:
                results[index] = exc
            finally:
                connection.close()

        threads = [threading.Thread(target=run, args=item) for item in enumerate(calls)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(30)
        return results

    def test_simultaneous_reports_of_one_problem_create_one_complaint(self):
        people, where = [user(f"s{n}") for n in range(8)], place().pk
        results = self.race(*[lambda p=p: report(p, location=where) for p in people])
        self.assertEqual(Complaint.objects.count(), 1)
        self.assertEqual(sum(isinstance(r, Complaint) for r in results), 1)
        self.assertEqual(sum(isinstance(r, services.PossibleDuplicates) for r in results), 7)

    def test_one_double_clicked_form_creates_one_complaint(self):
        ana, key, where = user("ana"), uuid.uuid4(), place().pk
        results = self.race(
            *[lambda: report(ana, submission_key=key, location=where) for _ in range(6)]
        )
        self.assertEqual(len({r.pk for r in results}), 1)
        self.assertEqual((Complaint.objects.count(), Report.objects.count()), (1, 1))

    def test_simultaneous_me_too_from_one_student_counts_once(self):
        complaint, ben = report(user("ana")), user("ben")
        results = self.race(
            *[lambda: services.support_complaint(ben, complaint.pk) for _ in range(8)]
        )
        self.assertEqual(sum(created for _, created in results), 1)
        self.assertEqual(complaint.reports.count(), 2)

    def test_opposite_merges_do_not_deadlock_or_form_a_cycle(self):
        ana, admin = user("ana"), user("ada", "admin")
        a = report(ana)
        b = report(ana, "Drain blocked with hair")
        results = self.race(
            lambda: services.merge(admin, a.pk, b.pk), lambda: services.merge(admin, b.pk, a.pk)
        )
        self.assertEqual(sum(isinstance(r, Complaint) for r in results), 1)
        self.assertEqual(sum(isinstance(r, ValidationError) for r in results), 1)
        self.assertEqual(Complaint.objects.filter(status="merged").count(), 1)

    def test_simultaneous_status_changes_keep_history_consistent(self):
        admin = user("ada", "admin")
        c = report(user("ana"))
        self.race(
            lambda: services.change_status(admin, c.pk, "resolved", notes="a"),
            lambda: services.change_status(admin, c.pk, "dismissed", notes="b"),
        )
        entries = list(StatusHistory.objects.filter(complaint=c))
        c.refresh_from_db()
        self.assertEqual(len(entries), 2)  # opened, then exactly one winner
        self.assertEqual(entries[-1].new_status, c.status)

    @override_settings(MAX_REPORTS_PER_HOUR=3)
    def test_hourly_limit_holds_under_parallel_requests(self):
        ana = user("ana")
        rooms = [place(f"R{n}").pk for n in range(8)]
        self.race(*[lambda r=r: report(ana, location=r) for r in rooms])
        self.assertEqual(Report.objects.count(), 3)
