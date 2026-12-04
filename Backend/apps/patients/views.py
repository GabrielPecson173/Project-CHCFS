from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import QuerySet
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, serializers, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.models import AuditLog
from apps.audit.services import record
from apps.patients.models import Patient
from apps.patients.permissions import PatientPermission
from apps.patients.selectors import get_preference, patient_list
from apps.patients.serializers import (
    PatientPreferenceSerializer,
    PatientPreferenceWriteSerializer,
    PatientSerializer,
    PatientWriteSerializer,
)
from apps.patients.services import create_patient, update_preferences


class PatientListCreateView(generics.ListCreateAPIView):
    permission_classes = [PatientPermission]
    serializer_class = PatientSerializer

    def get_queryset(self) -> QuerySet[Patient]:
        params = self.request.query_params
        return patient_list(
            self.request.user,
            include_inactive=params.get("include_inactive", "").lower() == "true",
            search=params.get("search", ""),
        )

    def create(self, request: Request, *args, **kwargs) -> Response:
        health_center = request.user.health_center
        if health_center is None:
            raise serializers.ValidationError(
                "Your account has no health center assigned."
            )
        serializer = PatientWriteSerializer(
            data=request.data, context={"health_center_id": health_center.pk}
        )
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        assigned_bhw = data.pop("assigned_bhw", None)
        try:
            patient = create_patient(health_center=health_center, **data)
        except DjangoValidationError as error:
            raise serializers.ValidationError(error.message_dict) from error
        if assigned_bhw is not None:
            patient.assigned_bhw = assigned_bhw
            patient.save(update_fields=["assigned_bhw", "updated_at"])
        record(
            request=request,
            action=AuditLog.Action.CREATE,
            target=patient,
            changed_fields=serializer.validated_data.keys(),
        )
        return Response(PatientSerializer(patient).data, status=status.HTTP_201_CREATED)


class PatientDetailView(generics.RetrieveUpdateDestroyAPIView):
    permission_classes = [PatientPermission]
    serializer_class = PatientSerializer
    http_method_names = ["get", "patch", "delete", "head", "options"]

    def get_queryset(self) -> QuerySet[Patient]:
        return patient_list(self.request.user, include_inactive=True)

    def retrieve(self, request: Request, *args, **kwargs) -> Response:
        patient = self.get_object()
        record(request=request, action=AuditLog.Action.READ, target=patient)
        return Response(PatientSerializer(patient).data)

    def update(self, request: Request, *args, **kwargs) -> Response:
        patient = self.get_object()
        serializer = PatientWriteSerializer(patient, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        changed = [
            name
            for name, value in serializer.validated_data.items()
            if getattr(patient, name) != value
        ]
        serializer.save()
        if changed:
            record(
                request=request,
                action=AuditLog.Action.UPDATE,
                target=patient,
                changed_fields=changed,
            )
        return Response(PatientSerializer(patient).data)

    def perform_destroy(self, instance: Patient) -> None:
        if not instance.is_active:
            return
        instance.is_active = False
        instance.deactivated_at = timezone.now()
        instance.save(update_fields=["is_active", "deactivated_at", "updated_at"])
        record(
            request=self.request,
            action=AuditLog.Action.DEACTIVATE,
            target=instance,
        )


class PatientPreferenceView(APIView):
    permission_classes = [PatientPermission]
    http_method_names = ["get", "patch", "head", "options"]

    def get_patient(self, pk: int) -> Patient:
        return get_object_or_404(
            patient_list(self.request.user, include_inactive=True), pk=pk
        )

    def get(self, request: Request, pk: int) -> Response:
        patient = self.get_patient(pk)
        return Response(PatientPreferenceSerializer(get_preference(patient)).data)

    def patch(self, request: Request, pk: int) -> Response:
        patient = self.get_patient(pk)
        serializer = PatientPreferenceWriteSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        try:
            preference, changed = update_preferences(
                patient=patient,
                recorded_by=request.user,
                **serializer.validated_data,
            )
        except DjangoValidationError as error:
            raise serializers.ValidationError(error.message_dict) from error
        if changed:
            record(
                request=request,
                action=AuditLog.Action.UPDATE,
                target=patient,
                changed_fields=changed,
            )
        return Response(PatientPreferenceSerializer(preference).data)
