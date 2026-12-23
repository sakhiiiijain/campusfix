from django.urls import path

from . import views

urlpatterns = [
    path("manage/", views.manage, name="manage"),
    path("manage/analytics/", views.analytics, name="analytics"),
    path("manage/pilot/", views.pilot, name="pilot"),
]
