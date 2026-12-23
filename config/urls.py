from django.urls import include, path
from django.utils.csp import CSP
from django.utils.decorators import method_decorator
from django.views.decorators.csp import csp_override
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerSplitView
from rest_framework.permissions import AllowAny
from rest_framework.routers import DefaultRouter

from complaints import api

router = DefaultRouter()
router.include_root_view = False
router.register("complaints", api.ComplaintViewSet)
router.register("locations", api.LocationViewSet)
router.register("notifications", api.NotificationViewSet)
router.register("users", api.UserViewSet)


# Swagger UI sets inline styles, so only this page relaxes the style policy.
@method_decorator(
    csp_override(
        {
            "default-src": [CSP.SELF],
            "style-src": [CSP.SELF, CSP.UNSAFE_INLINE],
            "img-src": [CSP.SELF, "data:"],
            "frame-ancestors": [CSP.NONE],
        }
    ),
    name="dispatch",
)
class ApiDocsView(SpectacularSwaggerSplitView):
    permission_classes = [AllowAny]


api_urls = [
    path("auth/register/", api.RegisterView.as_view()),
    path("auth/token/", api.TokenView.as_view()),
    path("me/", api.MeView.as_view()),
    path("analytics/", api.AnalyticsView.as_view()),
    path("schema/", SpectacularAPIView.as_view(permission_classes=[AllowAny]), name="schema"),
    path("docs/", ApiDocsView.as_view(url_name="schema"), name="api_docs"),
    path("", include(router.urls)),
]

urlpatterns = [
    path("", include("accounts.urls")),
    path("", include("insights.urls")),
    path("", include("complaints.urls")),
    path("api/v1/", include(api_urls)),
]
