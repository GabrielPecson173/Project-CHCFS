"""Appointment serializers.

Write serializers parse input and limit related objects to what the user can see.
Business rules (same center, staff role, inactive patient or type, future date,
status transitions, unique type name) live in services.py.
"""

from django.db.models import QuerySet
from rest_framework import serializers

from apps.accounts.models import User
from apps.accounts.selectors import user_list
from apps.accounts.serializers import HealthCenterSummarySerializer
from apps.appointments.models import Appointment, AppointmentType
from apps.appointments.selectors import ORDERINGS, appointment_type_list
from apps.patients.models import Patient
from apps.patients.selectors import patient_list


# --- Scoped related fields -----------------------------------------------
# All need "request" in serializer context.


class ScopedPatientField(serializers.PrimaryKeyRelatedField):
    def get_queryset(self) -> QuerySet[Patient]:
        # Inactive included so the service can return a clear error.
        return patient_list(self.context["request"].user, include_inactive=True)


class ScopedAppointmentTypeField(serializers.PrimaryKeyRelatedField):
    def get_queryset(self) -> QuerySet[AppointmentType]:
        return appointment_type_list(
            self.context["request"].user, include_inactive=True
        )


class ScopedStaffField(serializers.PrimaryKeyRelatedField):
    def get_queryset(self) -> QuerySet[User]:
        return user_list(self.context["request"].user)


# --- Read ----------------------------------------------------------------


class AppointmentTypeSerializer(serializers.ModelSerializer):
    health_center = HealthCenterSummarySerializer(read_only=True)

    class Meta:
        model = AppointmentType
        fields = [
            "id",
            "name",
            "duration_minutes",
            "instructions",
            "is_active",
            "health_center",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class AppointmentTypeSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = AppointmentType
        fields = ["id", "name", "duration_minutes", "instructions"]
        read_only_fields = fields


class PatientSummarySerializer(serializers.ModelSerializer):
    patient_number = serializers.CharField(read_only=True)
    full_name = serializers.CharField(read_only=True)

    class Meta:
        model = Patient
        fields = ["id", "patient_number", "full_name"]
        read_only_fields = fields


class StaffSummarySerializer(serializers.ModelSerializer):
    full_name = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "username", "full_name", "role"]
        read_only_fields = fields

    def get_full_name(self, user: User) -> str:
        return user.get_full_name() or user.username


class AppointmentSerializer(serializers.ModelSerializer):
    patient = PatientSummarySerializer(read_only=True)
    appointment_type = AppointmentTypeSummarySerializer(read_only=True)
    assigned_staff = StaffSummarySerializer(read_only=True)
    health_center = HealthCenterSummarySerializer(read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = Appointment
        fields = [
            "id",
            "patient",
            "appointment_type",
            "scheduled_at",
            "status",
            "status_display",
            "rescheduled_from",
            "assigned_staff",
            "notes",
            "health_center",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


# --- List filters --------------------------------------------------------


class AppointmentFilterSerializer(serializers.Serializer):
    """Query params for the appointment list."""

    # Comma separated for multi-select.
    status = serializers.CharField(required=False)
    appointment_type = serializers.CharField(required=False)
    patient = serializers.IntegerField(min_value=1, required=False)
    assigned_staff = serializers.IntegerField(min_value=1, required=False)
    date_from = serializers.DateField(required=False)
    date_to = serializers.DateField(required=False)
    search = serializers.CharField(required=False, allow_blank=True)
    ordering = serializers.ChoiceField(
        choices=list(ORDERINGS), default="-scheduled_at"
    )

    def validate_status(self, value: str) -> list[str]:
        statuses = value.split(",")
        if not set(statuses) <= set(Appointment.Status.values):
            raise serializers.ValidationError("Invalid status.")
        return statuses

    def validate_appointment_type(self, value: str) -> list[int]:
        ids = value.split(",")
        if not all(item.isascii() and item.isdigit() for item in ids):
            raise serializers.ValidationError("Invalid appointment type.")
        return [int(item) for item in ids]

    def validate(self, attrs: dict) -> dict:
        start, end = attrs.get("date_from"), attrs.get("date_to")
        if start and end and start > end:
            raise serializers.ValidationError(
                {"date_to": "End date cannot be before start date."}
            )
        return attrs

    def to_selector_kwargs(self) -> dict:
        names = {
            "status": "statuses",
            "appointment_type": "appointment_type_ids",
            "patient": "patient_id",
            "assigned_staff": "assigned_staff_id",
        }
        return {names.get(key, key): value for key, value in self.validated_data.items()}


# --- Write ---------------------------------------------------------------


class AppointmentTypeWriteSerializer(serializers.Serializer):
    """Create, or update with partial=True."""

    name = serializers.CharField(max_length=100)
    duration_minutes = serializers.IntegerField(
        min_value=1, max_value=32767, required=False
    )
    instructions = serializers.CharField(required=False, allow_blank=True)
    is_active = serializers.BooleanField(required=False)


class AppointmentCreateSerializer(serializers.Serializer):
    patient = ScopedPatientField()
    appointment_type = ScopedAppointmentTypeField()
    scheduled_at = serializers.DateTimeField()
    assigned_staff = ScopedStaffField(required=False, allow_null=True)
    notes = serializers.CharField(required=False, allow_blank=True)


class AppointmentUpdateSerializer(serializers.Serializer):
    """Use with partial=True. Patient never changes."""

    appointment_type = ScopedAppointmentTypeField()
    scheduled_at = serializers.DateTimeField()
    assigned_staff = ScopedStaffField(allow_null=True)
    notes = serializers.CharField(allow_blank=True)


class AppointmentStatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=Appointment.Status.choices)


class AppointmentRescheduleSerializer(serializers.Serializer):
    scheduled_at = serializers.DateTimeField()
    # Omit to keep current staff. null clears.
    assigned_staff = ScopedStaffField(required=False, allow_null=True)
