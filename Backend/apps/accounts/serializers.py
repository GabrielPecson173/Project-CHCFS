from django.contrib.auth import authenticate
from rest_framework import serializers

from apps.accounts.models import User
from apps.health_centers.models import HealthCenter


class HealthCenterSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = HealthCenter
        fields = ["id", "name"]
        read_only_fields = fields


class UserSerializer(serializers.ModelSerializer):
    health_center = HealthCenterSummarySerializer(read_only=True)

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "email",
            "first_name",
            "last_name",
            "role",
            "health_center",
        ]
        read_only_fields = fields


class StaffSerializer(serializers.ModelSerializer):
    """For assignee pickers. No email."""

    full_name = serializers.SerializerMethodField()
    health_center = HealthCenterSummarySerializer(read_only=True)

    class Meta:
        model = User
        fields = ["id", "username", "full_name", "role", "health_center"]
        read_only_fields = fields

    def get_full_name(self, user: User) -> str:
        return user.get_full_name() or user.username


class StaffFilterSerializer(serializers.Serializer):
    """Query params for the staff list. `role` is comma separated."""

    role = serializers.CharField(required=False)
    search = serializers.CharField(required=False, allow_blank=True)

    def validate_role(self, value: str) -> list[str]:
        roles = value.split(",")
        if not set(roles) <= set(User.Role.values):
            raise serializers.ValidationError("Invalid role.")
        return roles

    def to_selector_kwargs(self) -> dict:
        names = {"role": "roles"}
        return {names.get(key, key): value for key, value in self.validated_data.items()}


class LoginSerializer(serializers.Serializer):
    identifier = serializers.CharField(max_length=254)
    password = serializers.CharField(
        max_length=128,
        trim_whitespace=False,
        write_only=True,
    )

    def validate(self, attrs: dict) -> dict:
        user = authenticate(
            request=self.context["request"],
            username=attrs["identifier"],
            password=attrs["password"],
        )
        if user is None:
            raise serializers.ValidationError(
                "Invalid credentials.",
                code="invalid_credentials",
            )
        return {**attrs, "user": user}
