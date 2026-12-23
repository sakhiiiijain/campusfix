from django.conf import settings
from django.db import models


class DailyActivity(models.Model):
    """One row per person per day they used the product. Source for active users."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    date = models.DateField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "date"], name="activity_once_a_day")]
        indexes = [models.Index(fields=["date"])]
