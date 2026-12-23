import uuid

from django.test import TestCase, override_settings
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from complaints import services
from complaints.models import Complaint

from .base import PASSWORD, fast, photo, place, report, user

API = "/api/v1/"


@fast
class ApiTests(TestCase):
    def setUp(self):
        self.ana, self.ben = user("ana"), user("ben")
        self.sam, self.ada = user("sam", "staff"), user("ada", "admin")

    def as_(self, person):
        client = APIClient()
        token, _ = Token.objects.get_or_create(user=person)
        client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
        return client

    def body(self, **extra):
        return {
            "location": place().pk,
            "category": "plumbing",
            "title": "Tap leaking in washroom",
            "description": "Since Monday",
            "danger": 3,
        } | extra

    def test_register_login_me_logout(self):
        client = APIClient()
        data = {"name": "Neo", "email": "neo@test.invalid", "password": PASSWORD, "role": "admin"}
        self.assertEqual(client.post(API + "auth/register/", data).status_code, 201)
        self.assertEqual(client.post(API + "auth/register/", data).status_code, 400)
        bad = client.post(API + "auth/token/", {"email": data["email"], "password": "no"})
        self.assertEqual(bad.status_code, 400)
        good = client.post(API + "auth/token/", {"email": data["email"], "password": PASSWORD})
        client.credentials(HTTP_AUTHORIZATION=f"Token {good.json()['token']}")
        self.assertEqual(client.get(API + "me/").json()["role"], "student")
        self.assertEqual(client.delete(API + "auth/token/").status_code, 204)
        self.assertEqual(client.get(API + "me/").status_code, 401)

    def test_everything_needs_a_login(self):
        for path in ("complaints/", "locations/", "me/", "notifications/", "users/", "analytics/"):
            self.assertEqual(APIClient().get(API + path).status_code, 401, path)

    def test_create_retry_conflict_and_support(self):
        key = str(uuid.uuid4())
        ana, ben = self.as_(self.ana), self.as_(self.ben)
        first = ana.post(API + "complaints/", self.body(submission_key=key), format="json")
        self.assertEqual(first.status_code, 201)
        self.assertEqual(first.json()["score"], 32)
        retry = ana.post(API + "complaints/", self.body(submission_key=key), format="json")
        self.assertEqual((retry.status_code, retry.json()["id"]), (200, first.json()["id"]))

        clash = ben.post(API + "complaints/", self.body(), format="json")
        self.assertEqual(clash.status_code, 409)
        match = clash.json()["matches"][0]
        self.assertEqual((match["id"], match["score"]), (first.json()["id"], 1.0))

        url = f"{API}complaints/{match['id']}/support/"
        self.assertEqual(ben.post(url).status_code, 201)
        self.assertEqual(ben.post(url).status_code, 200)
        self.assertEqual(ben.post(url).json()["unique_reports"], 2)
        sent = ben.post(API + "complaints/", self.body(seen_ids=[match["id"]]), format="json")
        self.assertEqual(sent.status_code, 201)

    def test_check_duplicates(self):
        report(self.ana)
        body = {k: v for k, v in self.body(title="faucet dripping").items() if k != "danger"}
        found = self.as_(self.ben).post(API + "complaints/check-duplicates/", body, format="json")
        self.assertEqual(len(found.json()), 1)
        self.assertEqual(
            self.as_(self.sam).post(API + "complaints/check-duplicates/", body).status_code, 403
        )

    def test_photo_upload_and_validation(self):
        ana = self.as_(self.ana)
        made = ana.post(API + "complaints/", self.body(photos=[photo()]), format="multipart")
        self.assertEqual(made.status_code, 201, made.content)
        detail = ana.get(f"{API}complaints/{made.json()['id']}/").json()
        self.assertTrue(detail["reports"][0]["photos"][0]["image"].endswith(".jpg"))
        for bad in ({"danger": 6}, {"location": 999999}, {"title": "x"}, {"category": "nope"}):
            response = ana.post(API + "complaints/", self.body(**bad), format="json")
            self.assertEqual(response.status_code, 400, bad)

    def test_role_rules(self):
        c = report(self.ana)
        base = f"{API}complaints/{c.pk}/"
        admin_calls = {
            "assign/": {"staff": self.sam.pk},
            "danger/": {"danger": 4},
            "priority/": {"value": 50, "reason": "x"},
            "merge/": {"target": 1},
            "split/": {"reports": [1], "title": "Split off", "category": "other", "danger": 1},
        }
        for person in (self.ana, self.sam):
            for path, data in admin_calls.items():
                self.assertEqual(
                    self.as_(person).post(base + path, data, format="json").status_code, 403, path
                )
            for path in ("users/", "analytics/"):
                self.assertEqual(self.as_(person).get(API + path).status_code, 403)
        self.assertEqual(self.as_(self.sam).get(base).status_code, 404)
        self.assertEqual(self.as_(self.sam).post(API + "complaints/", self.body()).status_code, 403)
        self.assertEqual(
            self.as_(self.ana)
            .post(base + "status/", {"status": "resolved", "notes": "x"})
            .status_code,
            403,
        )
        self.assertEqual(self.as_(self.ada).get(API + "complaints/abc/").status_code, 404)

    def test_repair_workflow(self):
        c = report(self.ana)
        base = f"{API}complaints/{c.pk}/"
        ana, sam, ada = self.as_(self.ana), self.as_(self.sam), self.as_(self.ada)
        self.assertEqual(ada.post(base + "assign/", {"staff": self.sam.pk}).status_code, 200)
        self.assertEqual(sam.post(base + "status/", {"status": "in_progress"}).status_code, 200)
        self.assertEqual(sam.post(base + "status/", {"status": "resolved"}).status_code, 400)
        done = sam.post(
            base + "status/",
            {"status": "resolved", "notes": "New washer", "photos": [photo()]},
            format="multipart",
        )
        self.assertEqual(done.json()["status"], "resolved")
        self.assertEqual(ana.post(base + "feedback/", {"rating": 4}).status_code, 200)
        self.assertEqual(ana.post(base + "feedback/", {"rating": 6}).status_code, 400)
        self.assertEqual(
            ana.post(base + "reopen/", {"notes": "Drips"}).json()["status"], "reopened"
        )
        history = ana.get(base).json()["history"]
        self.assertEqual(len(history), 5)
        self.assertEqual(len(history[3]["photos"]), 1)
        self.assertTrue(ana.get(API + "notifications/").json()["count"] >= 3)

    def test_names_are_hidden_from_students_only(self):
        c = report(self.ana)
        url = f"{API}complaints/{c.pk}/"
        self.assertIsNone(self.as_(self.ben).get(url).json()["reports"][0]["reporter"])
        self.assertEqual(self.as_(self.ada).get(url).json()["reports"][0]["reporter"], "Ana")

    def test_merge_and_split(self):
        a = report(self.ana)
        b = report(self.ben, "Drain blocked with hair")
        ada = self.as_(self.ada)
        merged = ada.post(f"{API}complaints/{b.pk}/merge/", {"target": a.pk})
        self.assertEqual((merged.json()["id"], merged.json()["unique_reports"]), (a.pk, 2))
        rid = a.reports.get(user=self.ben).pk
        data = {"reports": [rid], "title": "Drain again", "category": "plumbing", "danger": 2}
        split = ada.post(f"{API}complaints/{a.pk}/split/", data, format="json")
        self.assertEqual(split.status_code, 201)
        self.assertEqual(Complaint.objects.get(pk=split.json()["id"]).reports.get().user, self.ben)

    def test_deactivated_user_token_stops_working(self):
        client = self.as_(self.sam)
        self.sam.is_active = False
        self.sam.save()
        self.assertEqual(client.get(API + "me/").status_code, 401)

    @override_settings(REQUIRE_EMAIL_VERIFICATION=True)
    def test_verification_applies_to_the_api_too(self):
        response = self.as_(self.ana).post(API + "complaints/", self.body(), format="json")
        self.assertEqual(response.status_code, 403)

    def test_schema_and_docs(self):
        self.assertEqual(self.client.get(API + "schema/").status_code, 200)
        self.assertEqual(self.client.get(API + "docs/").status_code, 200)

    def test_filters_match_the_web(self):
        report(self.ana)
        fan = report(self.ben, "Fan is dead", category="electrical", danger=5)
        found = self.as_(self.ana).get(API + "complaints/", {"danger": 5}).json()
        self.assertEqual([c["id"] for c in found["results"]], [fan.pk])
        self.assertTrue(found["results"][0]["is_emergency"])
        services.change_status(self.ada, fan.pk, "resolved", notes="ok")
        found = self.as_(self.ana).get(API + "complaints/", {"status": "active"}).json()
        self.assertEqual(found["count"], 1)
