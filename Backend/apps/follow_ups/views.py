from django.db.models import QuerySet
from rest_framework import generics, serializers, status
from rest_framework.request import Request
from rest_framework.response import Response

from apps.appointments.views import service_errors, validated
from apps.audit.models import AuditLog
from apps.audit.services import record
from apps.follow_ups.models import FollowUp
from apps.follow_ups.permissions import (
    CanLogContactAttempts,
    CanManageFollowUps,
    CanReadFollowUps,
    CanResolveEscalations,
    FollowUpPermission,
)
from apps.follow_ups.selectors import follow_up_list
from apps.follow_ups.serializers import (
    ContactAttemptCreateSerializer,
    EscalateSerializer,
    FollowUpAssignSerializer,
    FollowUpCloseSerializer,
    FollowUpCreateSerializer,
    FollowUpFilterSerializer,
    FollowUpSerializer,
    ResolveEscalationSerializer,
)
from apps.follow_ups.services import (
    assign_follow_up,
    close_follow_up,
    create_follow_up,
    escalate_follow_up,
    record_contact_attempt,
    resolve_escalation,
)

# Audit rows target the follow-up. Contact attempts and escalations have no
# health center of their own, and the audit log stores field names only.
CLOSE_FIELDS = ["closed_at", "closed_by", "closure_reason"]


def follow_up_queryset(user, **filters) -> QuerySet[FollowUp]:
    return follow_up_list(user, **filters).prefetch_related(
        "contact_attempts__staff",
        "escalations__flagged_by",
        "escalations__resolved_by",
    )


class FollowUpResponseMixin:
    def respond(
        self, follow_up: FollowUp, status_code: int = status.HTTP_200_OK
    ) -> Response:
        """Serialize from a fresh scoped query so annotations are present."""
        fresh = follow_up_queryset(self.request.user).get(pk=follow_up.pk)
        return Response(self.get_serializer(fresh).data, status=status_code)


class FollowUpListCreateView(FollowUpResponseMixin, generics.ListCreateAPIView):
    permission_classes = [FollowUpPermission]
    serializer_class = FollowUpSerializer

    def get_queryset(self) -> QuerySet[FollowUp]:
        filters = FollowUpFilterSerializer(data=self.request.query_params)
        filters.is_valid(raise_exception=True)
        return follow_up_queryset(self.request.user, **filters.to_selector_kwargs())

    def create(self, request: Request, *args, **kwargs) -> Response:
        data = validated(FollowUpCreateSerializer, self)
        with service_errors():
            follow_up = create_follow_up(**data, created_by=request.user)
        record(
            request=request,
            action=AuditLog.Action.CREATE,
            target=follow_up,
            changed_fields=data.keys(),
        )
        return self.respond(follow_up, status.HTTP_201_CREATED)


class FollowUpDetailView(generics.RetrieveAPIView):
    permission_classes = [CanReadFollowUps]
    serializer_class = FollowUpSerializer

    def get_queryset(self) -> QuerySet[FollowUp]:
        return follow_up_queryset(self.request.user)

    def retrieve(self, request: Request, *args, **kwargs) -> Response:
        follow_up = self.get_object()
        record(request=request, action=AuditLog.Action.READ, target=follow_up)
        return Response(self.get_serializer(follow_up).data)


class FollowUpActionView(FollowUpResponseMixin, generics.GenericAPIView):
    """Base for POST actions on one follow-up."""

    permission_classes = [CanManageFollowUps]
    serializer_class = FollowUpSerializer

    def get_queryset(self) -> QuerySet[FollowUp]:
        return follow_up_queryset(self.request.user)


class FollowUpAssignView(FollowUpActionView):
    def post(self, request: Request, *args, **kwargs) -> Response:
        follow_up = self.get_object()
        data = validated(FollowUpAssignSerializer, self)
        previous_id = follow_up.assigned_to_id
        with service_errors():
            follow_up = assign_follow_up(follow_up, **data)
        if follow_up.assigned_to_id != previous_id:
            record(
                request=request,
                action=AuditLog.Action.UPDATE,
                target=follow_up,
                changed_fields=["assigned_to"],
            )
        return self.respond(follow_up)


class ContactAttemptCreateView(FollowUpActionView):
    permission_classes = [CanLogContactAttempts]

    def post(self, request: Request, *args, **kwargs) -> Response:
        follow_up = self.get_object()
        data = validated(ContactAttemptCreateSerializer, self)
        with service_errors():
            record_contact_attempt(follow_up, staff=request.user, **data)
        record(
            request=request,
            action=AuditLog.Action.UPDATE,
            target=follow_up,
            changed_fields=["contact_attempts"],
        )
        return self.respond(follow_up, status.HTTP_201_CREATED)


class FollowUpCloseView(FollowUpActionView):
    def post(self, request: Request, *args, **kwargs) -> Response:
        follow_up = self.get_object()
        data = validated(FollowUpCloseSerializer, self)
        with service_errors():
            follow_up = close_follow_up(
                follow_up, closed_by=request.user, reason=data["reason"]
            )
        record(
            request=request,
            action=AuditLog.Action.UPDATE,
            target=follow_up,
            changed_fields=CLOSE_FIELDS,
        )
        return self.respond(follow_up)


class FollowUpEscalateView(FollowUpActionView):
    def post(self, request: Request, *args, **kwargs) -> Response:
        follow_up = self.get_object()
        data = validated(EscalateSerializer, self)
        with service_errors():
            escalate_follow_up(follow_up, flagged_by=request.user, **data)
        record(
            request=request,
            action=AuditLog.Action.UPDATE,
            target=follow_up,
            changed_fields=["escalation_flagged"],
        )
        return self.respond(follow_up, status.HTTP_201_CREATED)


class FollowUpResolveEscalationView(FollowUpActionView):
    permission_classes = [CanResolveEscalations]

    def post(self, request: Request, *args, **kwargs) -> Response:
        follow_up = self.get_object()
        data = validated(ResolveEscalationSerializer, self)
        escalation = follow_up.escalations.filter(resolved_at__isnull=True).first()
        if escalation is None:
            raise serializers.ValidationError(
                {"escalation": "This follow-up has no active escalation."}
            )
        with service_errors():
            resolve_escalation(escalation, resolved_by=request.user, **data)
        record(
            request=request,
            action=AuditLog.Action.UPDATE,
            target=follow_up,
            changed_fields=["escalation_resolved"],
        )
        return self.respond(follow_up)
