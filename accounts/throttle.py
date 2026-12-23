from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from .models import AuthAttempt

WINDOW = timedelta(minutes=15)


def client_ip(request):
    """The real client address, trusting only as many proxies as we were told exist."""
    hops = settings.TRUSTED_PROXY_COUNT
    forwarded = [p.strip() for p in request.headers.get("X-Forwarded-For", "").split(",") if p]
    if hops and len(forwarded) >= hops:
        return forwarded[-hops]
    return request.META.get("REMOTE_ADDR", "")


def _count(key):
    return AuthAttempt.objects.filter(key=key, created_at__gte=timezone.now() - WINDOW).count()


def _record(*keys):
    AuthAttempt.objects.filter(created_at__lt=timezone.now() - timedelta(days=1)).delete()
    AuthAttempt.objects.bulk_create(AuthAttempt(key=key[:320]) for key in keys)


def _login_limits(request, email):
    # A whole hostel can share one address, so the address limit is much looser.
    email = (email or "").strip().lower()
    ip = client_ip(request)
    return {f"login:{email}|{ip}": 8, f"login:{email}": 30, f"login-ip:{ip}": 200}


def login_blocked(request, email):
    return any(_count(key) >= limit for key, limit in _login_limits(request, email).items())


def login_failed(request, email):
    _record(*_login_limits(request, email))


def allow(request, action, limit):
    """Count one use of an anonymous action from this address. False when over the limit."""
    key = f"{action}:{client_ip(request)}"
    if _count(key) >= limit:
        return False
    _record(key)
    return True
