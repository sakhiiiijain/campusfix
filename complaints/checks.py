"""Deployment mistakes worth a warning, shown by `manage.py check --deploy` and in the build log."""

from django.conf import settings
from django.core.checks import Tags, Warning, register


@register(Tags.security, deploy=True)
def production_services(app_configs, **kwargs):
    found = []
    if not settings.USE_CLOUDINARY:
        found.append(
            Warning(
                "CLOUDINARY_URL is not set, so photos go to the local disk. Hosts such as Render "
                "erase it on every deploy.",
                id="campusfix.W001",
            )
        )
    if not settings.BREVO_API_KEY:
        found.append(
            Warning(
                "BREVO_API_KEY is not set, so emails are only printed to the log.",
                id="campusfix.W002",
            )
        )
        if settings.REQUIRE_EMAIL_VERIFICATION:
            found.append(
                Warning(
                    "Email verification is on but no email can be sent, so new students cannot "
                    "report anything.",
                    id="campusfix.W003",
                )
            )
    return found
