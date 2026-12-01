from django.utils import timezone
from rest_framework import serializers

from apps.accounts.serializers import HealthCenterSummarySerializer
from apps.patients.models import Patient

CONTACT_REQUIRED_MESSAGE = "Provide a contact number or an email address."


class PatientSerializer(serializers.ModelSerializer):
    patient_number = serializers.CharField(read_only=True)
    health_center = HealthCenterSummarySerializer(read_only=True)

    class Meta:
        model = Patient
        fields = [
            "id",
            "patient_number",
            "full_name",
            "date_of_birth",
            "contact_number",
            "email",
            "is_active",
            "health_center",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class PatientWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Patient
        fields = ["full_name", "date_of_birth", "contact_number", "email"]

    def validate_full_name(self, value: str) -> str:
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Full name is required.")
        return value

    def validate_date_of_birth(self, value):
        if value > timezone.localdate():
            raise serializers.ValidationError("Date of birth cannot be in the future.")
        return value

    def validate_contact_number(self, value: str) -> str:
        return value.strip()

    def validate_email(self, value: str) -> str:
        return value.strip().lower()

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