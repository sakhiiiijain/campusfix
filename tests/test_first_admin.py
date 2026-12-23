import io
import re

from django.core.management import call_command
from django.test import TestCase, override_settings

from accounts.models import User


@override_settings(REQUIRE_EMAIL_VERIFICATION=False)
class FirstAdminTests(TestCase):
    def test_printed_link_sets_a_password_once_and_allows_login(self):
        out = io.StringIO()
        call_command("ensure_admin", email="boss@example.com", stdout=out)
        path = re.search(r"https?://[^/\s]+(/password/\S+)", out.getvalue()).group(1)
        page = self.client.get(path, follow=True)
        self.assertContains(page, "Save password")
        form_url = page.redirect_chain[-1][0]
        new = {"new_password1": "Kite-harbour-92", "new_password2": "Kite-harbour-92"}
        done = self.client.post(form_url, new, follow=True)
        self.assertContains(done, "Password saved. You can log in now.")
        self.assertTrue(User.objects.get().has_usable_password())
        self.assertContains(self.client.get(path, follow=True), "This link no longer works")
        self.assertTrue(self.client.login(username="boss@example.com", password="Kite-harbour-92"))
