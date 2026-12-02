from django.utils import timezone
from rest_framework import serializers

from apps.accounts.serializers import HealthCenterSummarySerializer
from apps.patients.models import Patient

CONTACT_REQUIRED_MESSAGE = "Provide a contact number or an email address."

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
        return attrs