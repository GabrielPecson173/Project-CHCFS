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