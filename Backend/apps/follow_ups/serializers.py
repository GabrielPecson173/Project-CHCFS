"""Follow-up serializers.

Write serializers parse input and limit related objects to what the user can see.
Business rules (eligible appointment, attempt limit, roles, closure) live in
services.py and models.py.
"""

from django.db.models import QuerySet
from rest_framework import serializers

from apps.accounts.serializers import HealthCenterSummarySerializer
from apps.appointments.models import Appointment
from apps.appointments.selectors import appointment_list
from apps.appointments.serializers import (
    AppointmentTypeSummarySerializer,
    PatientSummarySerializer,
    ScopedStaffField,
    StaffSummarySerializer,
)
from apps.follow_ups.models import ContactAttempt, Escalation, FollowUp

BOOLEAN_CHOICES = ("true", "false")


class ScopedAppointmentField(serializers.PrimaryKeyRelatedField):
    def get_queryset(self) -> QuerySet[Appointment]:
        return appointment_list(self.context["request"].user)


# --- Read ----------------------------------------------------------------


class AppointmentSummarySerializer(serializers.ModelSerializer):
    appointment_type = AppointmentTypeSummarySerializer(read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = Appointment
        fields = [
            "id",
            "scheduled_at",
            "status",
            "status_display",
            "appointment_type",
        ]
        read_only_fields = fields


class ContactAttemptSerializer(serializers.ModelSerializer):
    staff = StaffSummarySerializer(read_only=True)
    is_successful = serializers.BooleanField(read_only=True)

    class Meta:
        model = ContactAttempt
        fields = [
            "id",
            "attempt_number",
            "attempted_at",
            "channel",
            "outcome",
            "is_successful",
            "staff",
            "notes",
            "created_at",
        ]
        read_only_fields = fields


class EscalationSerializer(serializers.ModelSerializer):
    flagged_by = StaffSummarySerializer(read_only=True)
    resolved_by = StaffSummarySerializer(read_only=True)

    class Meta:
        model = Escalation
        fields = [
            "id",
            "flagged_at",
            "flagged_by",
            "reason",
            "resolved_at",
            "resolved_by",
            "resolution_notes",
        ]
        read_only_fields = fields


class FollowUpSerializer(serializers.ModelSerializer):
    """Needs the `is_overdue` and `has_active_escalation` annotations."""

    appointment = AppointmentSummarySerializer(read_only=True)
    patient = PatientSummarySerializer(source="appointment.patient", read_only=True)
    health_center = HealthCenterSummarySerializer(read_only=True)
    assigned_to = StaffSummarySerializer(read_only=True)
    closed_by = StaffSummarySerializer(read_only=True)
    is_open = serializers.SerializerMethodField()
    is_overdue = serializers.BooleanField(read_only=True)
    has_active_escalation = serializers.BooleanField(read_only=True)
    attempt_count = serializers.SerializerMethodField()
    contact_attempts = ContactAttemptSerializer(many=True, read_only=True)
    escalations = EscalationSerializer(many=True, read_only=True)

    class Meta:
        model = FollowUp
        fields = [
            "id",
            "appointment",
            "patient",
            "health_center",
            "assigned_to",
            "is_open",
            "is_overdue",
            "has_active_escalation",
            "attempt_count",
            "contact_attempts",
            "escalations",
            "closed_at",
            "closed_by",
            "closure_reason",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_is_open(self, follow_up: FollowUp) -> bool:
        return follow_up.closed_at is None

    def get_attempt_count(self, follow_up: FollowUp) -> int:
        # Uses the prefetched rows. No extra query per follow-up.
        return len(follow_up.contact_attempts.all())


# --- List filters --------------------------------------------------------


class FollowUpFilterSerializer(serializers.Serializer):
    """Query params for the follow-up list. Booleans are "true" or "false"."""

    is_open = serializers.ChoiceField(choices=BOOLEAN_CHOICES, required=False)
    overdue = serializers.ChoiceField(choices=BOOLEAN_CHOICES, required=False)
    escalated = serializers.ChoiceField(choices=BOOLEAN_CHOICES, required=False)
    assigned_to = serializers.IntegerField(min_value=1, required=False)
    patient = serializers.IntegerField(min_value=1, required=False)

    def to_selector_kwargs(self) -> dict:
        names = {"assigned_to": "assigned_to_id", "patient": "patient_id"}
        booleans = {"is_open", "overdue", "escalated"}
        return {
            names.get(key, key): (value == "true" if key in booleans else value)
            for key, value in self.validated_data.items()
        }


# --- Write ---------------------------------------------------------------


class FollowUpCreateSerializer(serializers.Serializer):
    appointment = ScopedAppointmentField()
    assigned_to = ScopedStaffField(required=False, allow_null=True)


class FollowUpAssignSerializer(serializers.Serializer):
    # null clears the assignee.
    assigned_to = ScopedStaffField(allow_null=True)


class ContactAttemptCreateSerializer(serializers.Serializer):
    channel = serializers.ChoiceField(choices=ContactAttempt.Channel.choices)
    outcome = serializers.ChoiceField(choices=ContactAttempt.Outcome.choices)
    attempted_at = serializers.DateTimeField(required=False)
    notes = serializers.CharField(required=False, allow_blank=True)


class FollowUpCloseSerializer(serializers.Serializer):
    reason = serializers.ChoiceField(choices=FollowUp.ClosureReason.choices)


class EscalateSerializer(serializers.Serializer):
    reason = serializers.CharField()


class ResolveEscalationSerializer(serializers.Serializer):
    resolution_notes = serializers.CharField(required=False, allow_blank=True)
