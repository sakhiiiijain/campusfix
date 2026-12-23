from django.utils import timezone

from .models import DailyActivity


class DailyActivityMiddleware:
    """Record that a signed-in person used the site today, at most one write a day."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = request.user
        if user.is_authenticated:
            today = timezone.localdate()
            if request.session.get("seen") != today.isoformat():
                DailyActivity.objects.bulk_create(
                    [DailyActivity(user=user, date=today)], ignore_conflicts=True
                )
                request.session["seen"] = today.isoformat()
        return self.get_response(request)
