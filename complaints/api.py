"""REST API under /api/v1/. Thin: validate input, call services, serialise the result."""

import uuid

from django.contrib.auth import authenticate
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import Http404
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.authtoken.models import Token
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.views import exception_handler as drf_exception_handler

from accounts import throttle
from accounts.forms import RegisterForm
from accounts.models import User
from insights import metrics

from . import services
from .filters import SORTS, STATUS_GROUPS, apply_filters
from .images import clean_photos
from .models import Complaint, Location, Notification, Photo, Report, StatusHistory


def exception_handler(exc, context):
    """Turn service-layer exceptions into JSON."""
    if isinstance(exc, services.PossibleDuplicates):
        body = {
            "detail": "Similar open complaints exist here. Support one of them, or send their ids "
            "in seen_ids to confirm yours is different.",
            "matches": MatchSerializer(
                [{"complaint": c, "score": s} for c, s in exc.matches], many=True
            ).data,
        }
        return Response(body, status=status.HTTP_409_CONFLICT)
    if isinstance(exc, ValidationError):
        exc = serializers.ValidationError({"detail": " ".join(exc.messages)})
    return drf_exception_handler(exc, context)


class IsAdmin(BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.is_admin


# --- Serializers --------------------------------------------------------------


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "name", "email", "role", "trade", "email_verified", "created_at"]


class LocationSerializer(serializers.ModelSerializer):
    label = serializers.CharField(source="__str__", read_only=True)

    class Meta:
        model = Location
        fields = ["id", "building", "block", "floor", "room", "label"]


class PhotoSerializer(serializers.ModelSerializer):
    class Meta:
        model = Photo
        fields = ["id", "image", "created_at"]


class ReportSerializer(serializers.ModelSerializer):
    photos = PhotoSerializer(many=True, read_only=True)
    reporter = serializers.SerializerMethodField(
        help_text="Name; null when the caller is a student."
    )
    mine = serializers.SerializerMethodField()

    class Meta:
        model = Report
        fields = ["id", "reporter", "mine", "description", "photos", "created_at"]

    def get_reporter(self, report) -> str | None:
        user = self.context["request"].user
        return None if user.is_student and report.user_id != user.id else report.user.name

    def get_mine(self, report) -> bool:
        return report.user_id == self.context["request"].user.id


class HistorySerializer(serializers.ModelSerializer):
    photos = PhotoSerializer(many=True, read_only=True)
    changed_by_role = serializers.CharField(source="changed_by.role", read_only=True)

    class Meta:
        model = StatusHistory
        fields = [
            "id",
            "old_status",
            "new_status",
            "changed_by_role",
            "changed_at",
            "notes",
            "photos",
        ]


class ComplaintSerializer(serializers.ModelSerializer):
    location = LocationSerializer(read_only=True)
    assigned_to = serializers.SerializerMethodField(help_text="Name; trade when a student asks.")
    unique_reports = serializers.IntegerField(read_only=True)
    days_waiting = serializers.IntegerField(read_only=True)
    base_score = serializers.IntegerField(read_only=True)
    score = serializers.IntegerField(read_only=True)
    is_emergency = serializers.BooleanField(read_only=True)

    class Meta:
        model = Complaint
        fields = [
            "id", "location", "category", "title", "danger", "danger_confirmed", "is_emergency",
            "status", "assigned_to", "merged_into", "unique_reports", "days_waiting", "base_score",
            "priority_override", "score", "created_at", "updated_at", "resolved_at",
        ]  # fmt: skip

    def get_assigned_to(self, complaint) -> str | None:
        staff = complaint.assigned_to
        if staff and self.context["request"].user.is_student:
            return staff.trade or "Maintenance staff"
        return staff.name if staff else None


class ComplaintDetailSerializer(ComplaintSerializer):
    reports = ReportSerializer(many=True, read_only=True)
    history = HistorySerializer(many=True, read_only=True)

    class Meta(ComplaintSerializer.Meta):
        fields = [*ComplaintSerializer.Meta.fields, "reports", "history"]


class MatchSerializer(serializers.Serializer):
    id = serializers.IntegerField(source="complaint.id")
    title = serializers.CharField(source="complaint.title")
    status = serializers.CharField(source="complaint.status")
    created_at = serializers.DateTimeField(source="complaint.created_at")
    score = serializers.FloatField()


class PhotosMixin(serializers.Serializer):
    photos = serializers.ListField(
        child=serializers.FileField(), required=False, help_text="JPEG, PNG or WebP, up to 4."
    )

    def validate_photos(self, files):
        return clean_photos(files)


class DuplicateCheckSerializer(serializers.Serializer):
    location = serializers.PrimaryKeyRelatedField(queryset=Location.objects.filter(is_active=True))
    category = serializers.ChoiceField(choices=Complaint.Category)
    title = serializers.CharField(min_length=5, max_length=120)
    description = serializers.CharField(max_length=2000, required=False, default="")


class SubmitSerializer(PhotosMixin, DuplicateCheckSerializer):
    description = serializers.CharField(max_length=2000)
    danger = serializers.ChoiceField(choices=Complaint.Danger)
    submission_key = serializers.UUIDField(
        required=False, help_text="Send the same UUID when retrying, so a retry never duplicates."
    )
    seen_ids = serializers.ListField(child=serializers.IntegerField(), required=False, default=list)


class SupportSerializer(PhotosMixin):
    description = serializers.CharField(
        max_length=2000, required=False, default="", allow_blank=True
    )


class NoteSerializer(PhotosMixin):
    notes = serializers.CharField(max_length=2000, required=False, default="", allow_blank=True)


class StatusSerializer(NoteSerializer):
    status = serializers.ChoiceField(choices=Complaint.Status)


class AssignSerializer(serializers.Serializer):
    staff = serializers.IntegerField()


class DangerSerializer(serializers.Serializer):
    danger = serializers.ChoiceField(choices=Complaint.Danger)
    reason = serializers.CharField(max_length=200, required=False, default="", allow_blank=True)


class PrioritySerializer(serializers.Serializer):
    value = serializers.IntegerField(min_value=0, max_value=999, allow_null=True)
    reason = serializers.CharField(max_length=200, required=False, default="", allow_blank=True)


class MergeSerializer(serializers.Serializer):
    target = serializers.IntegerField(help_text="The complaint to keep.")


class SplitSerializer(serializers.Serializer):
    reports = serializers.ListField(child=serializers.IntegerField(), min_length=1)
    title = serializers.CharField(min_length=5, max_length=120)
    category = serializers.ChoiceField(choices=Complaint.Category)
    danger = serializers.ChoiceField(choices=Complaint.Danger)
    location = serializers.IntegerField(required=False)


class FeedbackSerializer(serializers.Serializer):
    rating = serializers.IntegerField(min_value=1, max_value=5)
    comment = serializers.CharField(max_length=500, required=False, default="", allow_blank=True)


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ["id", "complaint", "text", "read_at", "created_at"]


# --- Views --------------------------------------------------------------------

LIST_PARAMETERS = [
    OpenApiParameter("q", str, description="Search title, place, description or #number"),
    OpenApiParameter(
        "status", str, enum=[*STATUS_GROUPS, *Complaint.Status.values, "all"], required=False
    ),
    OpenApiParameter("category", str, enum=Complaint.Category.values),
    OpenApiParameter("building", str),
    OpenApiParameter("danger", int),
    OpenApiParameter("mine", bool, description="Only complaints the caller reported"),
    OpenApiParameter("sort", str, enum=list(SORTS)),
]


class ComplaintViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = ComplaintSerializer
    queryset = Complaint.objects.none()

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return self.queryset
        found = services.visible_complaints(self.request.user)
        if self.action == "retrieve":
            found = found.prefetch_related(
                "reports__user", "reports__photos", "history__changed_by", "history__photos"
            )
        return found.with_priority()

    def get_serializer_class(self):
        return ComplaintDetailSerializer if self.action == "retrieve" else ComplaintSerializer

    def _input(self, serializer_class):
        serializer = serializer_class(data=self.request.data)
        serializer.is_valid(raise_exception=True)
        return serializer.validated_data

    def _show(self, pk, code=status.HTTP_200_OK):
        complaint = services.visible_complaints(self.request.user).with_priority().get(pk=pk)
        return Response(
            ComplaintSerializer(complaint, context={"request": self.request}).data, code
        )

    def _check_visible(self, pk):
        if not str(pk).isdecimal():
            raise Http404
        get_object_or_404(services.visible_complaints(self.request.user), pk=pk)
        return int(pk)

    @extend_schema(parameters=LIST_PARAMETERS)
    def list(self, request):
        found = apply_filters(
            services.visible_complaints(request.user), request.query_params, request.user
        )
        page = self.paginate_queryset(found)
        return self.get_paginated_response(self.get_serializer(page, many=True).data)

    @extend_schema(
        request=SubmitSerializer,
        responses={201: ComplaintSerializer, 409: MatchSerializer(many=True)},
    )
    def create(self, request):
        data = self._input(SubmitSerializer)
        complaint, created = services.submit_complaint(
            request.user,
            location_id=data["location"].pk,
            category=data["category"],
            title=data["title"],
            description=data["description"],
            danger=data["danger"],
            photos=data.get("photos", ()),
            submission_key=data.get("submission_key") or uuid.uuid4(),
            seen_ids=data["seen_ids"],
        )
        return self._show(complaint.pk, 201 if created else 200)

    @extend_schema(request=DuplicateCheckSerializer, responses=MatchSerializer(many=True))
    @action(detail=False, methods=["post"], url_path="check-duplicates")
    def check_duplicates(self, request):
        if request.user.is_staff_member:
            raise PermissionDenied("Staff cannot search the shared board.")
        data = self._input(DuplicateCheckSerializer)
        matches = services.find_duplicates(
            data["location"].pk, data["category"], data["title"], data["description"]
        )
        rows = [{"complaint": c, "score": s} for c, s in matches]
        return Response(MatchSerializer(rows, many=True).data)

    @extend_schema(request=SupportSerializer, responses=ComplaintSerializer)
    @action(detail=True, methods=["post"])
    def support(self, request, pk=None):
        pk, data = self._check_visible(pk), self._input(SupportSerializer)
        _, created = services.support_complaint(
            request.user, pk, description=data["description"], photos=data.get("photos", ())
        )
        return self._show(pk, 201 if created else 200)

    @extend_schema(request=NoteSerializer, responses=ComplaintSerializer)
    @action(detail=True, methods=["post"])
    def reopen(self, request, pk=None):
        pk, data = self._check_visible(pk), self._input(NoteSerializer)
        services.reopen_complaint(
            request.user, pk, notes=data["notes"], photos=data.get("photos", ())
        )
        return self._show(pk)

    @extend_schema(request=FeedbackSerializer, responses=ComplaintSerializer)
    @action(detail=True, methods=["post"])
    def feedback(self, request, pk=None):
        pk = self._check_visible(pk)
        services.give_feedback(request.user, pk, **self._input(FeedbackSerializer))
        return self._show(pk)

    @extend_schema(request=StatusSerializer, responses=ComplaintSerializer)
    @action(detail=True, methods=["post"], url_path="status")
    def change_status(self, request, pk=None):
        pk, data = self._check_visible(pk), self._input(StatusSerializer)
        services.change_status(
            request.user, pk, data["status"], notes=data["notes"], photos=data.get("photos", ())
        )
        return self._show(pk)

    @extend_schema(request=AssignSerializer, responses=ComplaintSerializer)
    @action(detail=True, methods=["post"], permission_classes=[IsAdmin])
    def assign(self, request, pk=None):
        pk = self._check_visible(pk)
        services.assign(request.user, pk, self._input(AssignSerializer)["staff"])
        return self._show(pk)

    @extend_schema(request=DangerSerializer, responses=ComplaintSerializer)
    @action(detail=True, methods=["post"], permission_classes=[IsAdmin])
    def danger(self, request, pk=None):
        pk = self._check_visible(pk)
        services.set_danger(request.user, pk, **self._input(DangerSerializer))
        return self._show(pk)

    @extend_schema(request=PrioritySerializer, responses=ComplaintSerializer)
    @action(detail=True, methods=["post"], permission_classes=[IsAdmin])
    def priority(self, request, pk=None):
        pk = self._check_visible(pk)
        services.set_priority_override(request.user, pk, **self._input(PrioritySerializer))
        return self._show(pk)

    @extend_schema(request=MergeSerializer, responses=ComplaintSerializer)
    @action(detail=True, methods=["post"], permission_classes=[IsAdmin])
    def merge(self, request, pk=None):
        pk = self._check_visible(pk)
        target = services.merge(request.user, pk, self._input(MergeSerializer)["target"])
        return self._show(target.pk)

    @extend_schema(request=SplitSerializer, responses={201: ComplaintSerializer})
    @action(detail=True, methods=["post"], permission_classes=[IsAdmin])
    def split(self, request, pk=None):
        pk, data = self._check_visible(pk), self._input(SplitSerializer)
        new = services.split(
            request.user,
            pk,
            data["reports"],
            title=data["title"],
            category=data["category"],
            danger=data["danger"],
            location_id=data.get("location"),
        )
        return self._show(new.pk, 201)


class LocationViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Location.objects.filter(is_active=True)
    serializer_class = LocationSerializer


class NotificationViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = NotificationSerializer
    queryset = Notification.objects.none()

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return self.queryset
        return self.request.user.notifications.all()


class UserViewSet(viewsets.ReadOnlyModelViewSet):
    """Admins only."""

    permission_classes = [IsAdmin]
    queryset = User.objects.all()
    serializer_class = UserSerializer


class MeView(APIView):
    @extend_schema(responses=UserSerializer)
    def get(self, request):
        return Response(UserSerializer(request.user).data)


class AnalyticsView(APIView):
    """Admins only. Null means there is no data for that metric yet."""

    permission_classes = [IsAdmin]

    @extend_schema(responses={200: dict})
    def get(self, request):
        return Response({**metrics.summary(), "weekly": metrics.weekly()})


TOKEN_RESPONSE = inline_serializer("TokenResponse", {"token": serializers.CharField()})


class RegisterView(APIView):
    """Creates a student account. Any role in the request is ignored."""

    authentication_classes, permission_classes = [], [AllowAny]

    class Input(serializers.Serializer):
        name = serializers.CharField(max_length=120)
        email = serializers.EmailField()
        password = serializers.CharField(write_only=True)

        class Meta:
            ref_name = "Register"

    @extend_schema(request=Input, responses={201: TOKEN_RESPONSE})
    def post(self, request):
        if not throttle.allow(request, "register", 60):
            return Response({"detail": "Too many sign-ups from this network."}, status=429)
        form = RegisterForm(request.data)
        if not form.is_valid():
            return Response(form.errors, status=400)
        return Response({"token": Token.objects.create(user=form.save()).key}, status=201)


class TokenView(APIView):
    authentication_classes, permission_classes = [], [AllowAny]

    class Input(serializers.Serializer):
        email = serializers.EmailField()
        password = serializers.CharField(write_only=True)

        class Meta:
            ref_name = "Token"

    @extend_schema(request=Input, responses=TOKEN_RESPONSE)
    def post(self, request):
        data = self.Input(data=request.data)
        data.is_valid(raise_exception=True)
        email, password = data.validated_data["email"], data.validated_data["password"]
        if throttle.login_blocked(request, email):
            return Response({"detail": "Too many attempts. Wait 15 minutes."}, status=429)
        user = authenticate(request, username=email, password=password)
        if user is None:
            throttle.login_failed(request, email)
            return Response({"detail": "That email and password do not match."}, status=400)
        return Response({"token": Token.objects.get_or_create(user=user)[0].key})

    @extend_schema(request=None, responses={204: None})
    def delete(self, request):
        """Revoke the token sent in the Authorization header."""
        key = request.headers.get("Authorization", "").removeprefix("Token ").strip()
        Token.objects.filter(key=key).delete()
        return Response(status=204)
