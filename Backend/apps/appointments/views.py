from collections.abc import Iterator
from contextlib import contextmanager

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import QuerySet
from rest_framework import generics, serializers, status
from rest_framework.request import Request
from rest_framework.response import Response

from apps.appointments.models import Appointment, AppointmentType
from apps.appointments.permissions import AppointmentPermission
from apps.appointments.selectors import appointment_list, appointment_type_list
from apps.appointments.serializers import (
    AppointmentCreateSerializer,
    AppointmentFilterSerializer,
    AppointmentRescheduleSerializer,
    AppointmentSerializer,
    AppointmentStatusSerializer,
    AppointmentTypeSerializer,
    AppointmentTypeWriteSerializer,
    AppointmentUpdateSerializer,
)
from apps.appointments.services import (
    change_status,
    create_appointment,
    create_appointment_type,
    reschedule_appointment,
    update_appointment,
    update_appointment_type,
)
from apps.audit.models import AuditLog
from apps.audit.services import record


@contextmanager
def service_errors() -> Iterator[None]:
    """Turn service-layer validation errors into 400 responses."""
    try:
        yield
    except DjangoValidationError as error:
        raise serializers.ValidationError(
            serializers.as_serializer_error(error)
        ) from error


def validated(
    serializer_class: type[serializers.Serializer],
    view: generics.GenericAPIView,
    **kwargs,
) -> dict:
    serializer = serializer_class(
        data=view.request.data, context=view.get_serializer_context(), **kwargs
    )
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data


# --- Appointment types ---------------------------------------------------


class AppointmentTypeListCreateView(generics.ListCreateAPIView):
    permission_classes = [AppointmentPermission]
    serializer_class = AppointmentTypeSerializer

    def get_queryset(self) -> QuerySet[AppointmentType]:
        include_inactive = self.request.query_params.get("include_inactive", "")
        return appointment_type_list(
            self.request.user, include_inactive=include_inactive.lower() == "true"
        )

    def create(self, request: Request, *args, **kwargs) -> Response:
        data = validated(AppointmentTypeWriteSerializer, self)
        with service_errors():
            appointment_type = create_appointment_type(
                health_center=request.user.health_center, **data
            )
        record(
            request=request,
            action=AuditLog.Action.CREATE,
            target=appointment_type,
            changed_fields=data.keys(),
        )
        return Response(
            self.get_serializer(appointment_type).data,
            status=status.HTTP_201_CREATED,
        )


class AppointmentTypeDetailView(generics.RetrieveUpdateAPIView):
    permission_classes = [AppointmentPermission]
    serializer_class = AppointmentTypeSerializer
    http_method_names = ["get", "patch", "head", "options"]

    def get_queryset(self) -> QuerySet[AppointmentType]:
        return appointment_type_list(self.request.user, include_inactive=True)

    def update(self, request: Request, *args, **kwargs) -> Response:
        appointment_type = self.get_object()
        data = validated(AppointmentTypeWriteSerializer, self, partial=True)
        with service_errors():
            appointment_type, changed = update_appointment_type(
                appointment_type, **data
            )
        if changed:
            record(
                request=request,
                action=AuditLog.Action.UPDATE,
                target=appointment_type,
                changed_fields=changed,
            )
        return Response(self.get_serializer(appointment_type).data)


# --- Appointments --------------------------------------------------------


class AppointmentListCreateView(generics.ListCreateAPIView):
    permission_classes = [AppointmentPermission]
    serializer_class = AppointmentSerializer

    def get_queryset(self) -> QuerySet[Appointment]:
        filters = AppointmentFilterSerializer(data=self.request.query_params)
        filters.is_valid(raise_exception=True)
        return appointment_list(self.request.user, **filters.to_selector_kwargs())

    def create(self, request: Request, *args, **kwargs) -> Response:
        data = validated(AppointmentCreateSerializer, self)
        with service_errors():
            appointment = create_appointment(**data, created_by=request.user)
        record(
            request=request,
            action=AuditLog.Action.CREATE,
            target=appointment,
            changed_fields=data.keys(),
        )
        return Response(
            self.get_serializer(appointment).data, status=status.HTTP_201_CREATED
        )


class AppointmentDetailView(generics.RetrieveUpdateAPIView):
    permission_classes = [AppointmentPermission]
    serializer_class = AppointmentSerializer
    http_method_names = ["get", "patch", "head", "options"]

    def get_queryset(self) -> QuerySet[Appointment]:
        return appointment_list(self.request.user)

    def retrieve(self, request: Request, *args, **kwargs) -> Response:
        appointment = self.get_object()
        record(request=request, action=AuditLog.Action.READ, target=appointment)
        return Response(self.get_serializer(appointment).data)

    def update(self, request: Request, *args, **kwargs) -> Response:
        appointment = self.get_object()
        data = validated(AppointmentUpdateSerializer, self, partial=True)
        with service_errors():
            appointment, changed = update_appointment(appointment, **data)
        if changed:
            record(
                request=request,
                action=AuditLog.Action.UPDATE,
                target=appointment,
                changed_fields=changed,
            )
        return Response(self.get_serializer(appointment).data)


class AppointmentStatusView(generics.GenericAPIView):
    permission_classes = [AppointmentPermission]
    serializer_class = AppointmentSerializer

    def get_queryset(self) -> QuerySet[Appointment]:
        return appointment_list(self.request.user)

    def post(self, request: Request, *args, **kwargs) -> Response:
        appointment = self.get_object()
        data = validated(AppointmentStatusSerializer, self)
        with service_errors():
            appointment = change_status(
                appointment, **data, changed_by=request.user
            )
        record(
            request=request,
            action=AuditLog.Action.UPDATE,
            target=appointment,
            changed_fields=["status"],
        )
        if appointment.created_follow_up:
            record(
                request=request,
                action=AuditLog.Action.CREATE,
                target=appointment.created_follow_up,
                changed_fields=["appointment", "assigned_to"],
            )
        return Response(self.get_serializer(appointment).data)


class AppointmentRescheduleView(generics.GenericAPIView):
    permission_classes = [AppointmentPermission]
    serializer_class = AppointmentSerializer

    def get_queryset(self) -> QuerySet[Appointment]:
        return appointment_list(self.request.user)

    def post(self, request: Request, *args, **kwargs) -> Response:
        appointment = self.get_object()
        data = validated(AppointmentRescheduleSerializer, self)
        with service_errors():
            old, new = reschedule_appointment(
                appointment, **data, created_by=request.user
            )
        record(
            request=request,
            action=AuditLog.Action.UPDATE,
            target=old,
            changed_fields=["status"],
        )
        record(
            request=request,
            action=AuditLog.Action.CREATE,
            target=new,
            changed_fields=data.keys(),
        )
        return Response(self.get_serializer(new).data, status=status.HTTP_201_CREATED)
