from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import QuerySet
from rest_framework import generics, serializers, status
from rest_framework.request import Request
from rest_framework.response import Response

from apps.patients.models import Patient
from apps.patients.permissions import PatientPermission
from apps.patients.selectors import patient_list
from apps.patients.serializers import PatientSerializer, PatientWriteSerializer
from apps.patients.services import create_patient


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
        serializer = PatientWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            patient = create_patient(
                health_center=health_center, **serializer.validated_data
            )
        except DjangoValidationError as error:
            raise serializers.ValidationError(error.message_dict) from error
        return Response(PatientSerializer(patient).data, status=status.HTTP_201_CREATED)


class PatientDetailView(generics.RetrieveUpdateDestroyAPIView):
    permission_classes = [PatientPermission]
    serializer_class = PatientSerializer
    http_method_names = ["get", "patch", "delete", "head", "options"]

    def get_queryset(self) -> QuerySet[Patient]:
        return patient_list(self.request.user, include_inactive=True)

    def update(self, request: Request, *args, **kwargs) -> Response:
        patient = self.get_object()
        serializer = PatientWriteSerializer(patient, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(PatientSerializer(patient).data)

    def perform_destroy(self, instance: Patient) -> None:
        instance.is_active = False
        instance.save(update_fields=["is_active", "updated_at"])