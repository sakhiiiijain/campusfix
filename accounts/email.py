"""Send mail through Brevo's HTTPS API.

Several hosts, Render's free plan among them, restrict outbound SMTP. An HTTPS call works
everywhere and needs no extra dependency.
"""

import json
import urllib.request
from email.utils import parseaddr

from django.conf import settings
from django.core.mail.backends.base import BaseEmailBackend

API_URL = "https://api.brevo.com/v3/smtp/email"


class BrevoBackend(BaseEmailBackend):
    def send_messages(self, email_messages):
        sent = 0
        for message in email_messages:
            try:
                self._send(message)
                sent += 1
            except Exception:
                if not self.fail_silently:
                    raise
        return sent

    def _send(self, message):
        name, address = parseaddr(message.from_email)
        # One "version" per person, so recipients never see each other's address.
        people = [*message.to, *message.cc, *message.bcc]
        payload = {
            "sender": {"name": name or "CampusFix", "email": address},
            "subject": message.subject,
            "textContent": message.body,
            "messageVersions": [{"to": [{"email": email}]} for email in people],
        }
        request = urllib.request.Request(
            API_URL,
            data=json.dumps(payload).encode(),
            headers={"api-key": settings.BREVO_API_KEY, "content-type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=10):  # noqa: S310 - fixed https URL
            pass
