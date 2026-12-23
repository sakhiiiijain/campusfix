from django.conf import settings


def product(request):
    user = getattr(request, "user", None)
    unread = 0
    if user and user.is_authenticated:
        unread = user.notifications.filter(read_at__isnull=True).count()
    return {
        "EMERGENCY_CONTACT": settings.EMERGENCY_CONTACT,
        "DEMO_MODE": settings.DEMO_MODE,
        "NEEDS_VERIFICATION": bool(
            settings.REQUIRE_EMAIL_VERIFICATION
            and user
            and user.is_authenticated
            and not user.email_verified
        ),
        "unread": unread,
    }
