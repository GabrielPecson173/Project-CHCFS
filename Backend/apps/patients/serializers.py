from django.utils import timezone
from rest_framework import serializers

from apps.accounts.models import User
from apps.accounts.serializers import HealthCenterSummarySerializer
from apps.patients.models import Patient, PatientPreference

CONTACT_REQUIRED_MESSAGE = "Provide a contact number or an email address."
BHW_WRONG_CENTER_MESSAGE = "BHW belongs to a different health center."

WRITABLE_FIELDS = [
    "first_name",
    "middle_name",
    "last_name",
    "suffix",
    "date_of_birth",
    "sex",
    "contact_number",
    "email",
    "address_line",
    "purok_sitio",
    "barangay",
    "emergency_contact_name",
    "emergency_contact_phone",
    "assigned_bhw",
]


class PatientSerializer(serializers.ModelSerializer):
    patient_number = serializers.CharField(read_only=True)
    full_name = serializers.CharField(read_only=True)
    health_center = HealthCenterSummarySerializer(read_only=True)

    class Meta:
        model = Patient
        fields = [
            "id",
            "patient_number",
            "full_name",
            *WRITABLE_FIELDS,
            "is_active",
            "deactivated_at",
            "health_center",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class PatientWriteSerializer(serializers.ModelSerializer):
    # Only active BHW accounts are valid choices. Anything else -> 400.
    assigned_bhw = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(role=User.Role.BHW, is_active=True),
        required=False,
        allow_null=True,
    )

    class Meta:
        model = Patient
        fields = WRITABLE_FIELDS

    def validate_date_of_birth(self, value):
        if value > timezone.localdate():
            raise serializers.ValidationError("Date of birth cannot be in the future.")
        return value

    def validate_email(self, value: str) -> str:
        return value.lower()

    def validate(self, attrs: dict) -> dict:
        current = self.instance
        contact_number = attrs.get(
            "contact_number", current.contact_number if current else ""
        )
        email = attrs.get("email", current.email if current else "")
        if not contact_number and not email:
            raise serializers.ValidationError(
                {
                    "contact_number": CONTACT_REQUIRED_MESSAGE,
                    "email": CONTACT_REQUIRED_MESSAGE,
                }
            )

        bhw = attrs.get("assigned_bhw")
        if bhw is not None:
            center_id = (
                current.health_center_id
                if current
                else self.context.get("health_center_id")
            )
            if bhw.health_center_id != center_id:
                raise serializers.ValidationError(
                    {"assigned_bhw": BHW_WRONG_CENTER_MESSAGE}
                )
        return attrs


class PatientPreferenceSerializer(serializers.ModelSerializer):
    consent_recorded_by_name = serializers.SerializerMethodField()

    class Meta:
        model = PatientPreference
        fields = [
            "preferred_channel",
            "language",
            "consent_status",
            "consent_recorded_at",
            "consent_recorded_by_name",
            "updated_at",
        ]
        read_only_fields = fields

    def get_consent_recorded_by_name(self, obj: PatientPreference) -> str | None:
        user = obj.consent_recorded_by
        if user is None:
            return None
        return user.get_full_name() or user.username


class PatientPreferenceWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = PatientPreference
        fields = ["preferred_channel", "language", "consent_status"]
