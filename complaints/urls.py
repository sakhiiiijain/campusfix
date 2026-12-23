from django.urls import path
from django.views.generic import TemplateView

from . import views

urlpatterns = [
    path("", views.landing, name="landing"),
    path("healthz", views.healthz, name="healthz"),
    path("privacy/", TemplateView.as_view(template_name="privacy.html"), name="privacy"),
    path("home/", views.home, name="home"),
    path("complaints/", views.board, name="board"),
    path("complaints/new/", views.complaint_new, name="complaint_new"),
    path("complaints/check/", views.check_duplicates, name="check_duplicates"),
    path("complaints/<int:pk>/", views.complaint_detail, name="complaint_detail"),
    path("complaints/<int:pk>/support/", views.support, name="support"),
    path("complaints/<int:pk>/reopen/", views.reopen, name="reopen"),
    path("complaints/<int:pk>/feedback/", views.feedback, name="feedback"),
    path("complaints/<int:pk>/status/", views.change_status, name="change_status"),
    path("complaints/<int:pk>/assign/", views.assign, name="assign"),
    path("complaints/<int:pk>/danger/", views.danger, name="danger"),
    path("complaints/<int:pk>/priority/", views.priority, name="priority"),
    path("complaints/<int:pk>/merge/", views.merge, name="merge"),
    path("complaints/<int:pk>/split/", views.split, name="split"),
    path("locations.json", views.locations_json, name="locations_json"),
    path("jobs/", views.jobs, name="jobs"),
    path("jobs/done/", views.jobs_done, name="jobs_done"),
    path("manage/complaints/", views.queue, name="queue"),
    path("manage/locations/", views.locations, name="locations"),
    path("manage/locations/qr/", views.qr_sheet, name="qr_sheet"),
    path("manage/locations/<int:pk>/toggle/", views.location_toggle, name="location_toggle"),
    path("notifications/", views.notifications, name="notifications"),
    path("media/<path:path>", views.media, name="media"),
]
