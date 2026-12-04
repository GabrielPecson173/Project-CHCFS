from typing import Any

from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from apps.accounts import services
from apps.accounts.models import User
from apps.health_centers.models import HealthCenter

MANAGEABLE_ROLE_CHOICES = [
    (value, label)
    for value, label in User.Role.choices
    if value != User.Role.SYSTEM_ADMIN
]

IMMUTABLE_UPDATE_FIELDS = {
    "username": "Username",
    "health_center": "Health center",
    "is_active": "Active status",
    "password": "Password",
}


def validate_new_password(password: str, user: User) -> None:
    """Run Django's password validators against the account being set."""
    try:
        validate_password(password, user=user)
    except DjangoValidationError as exc:
        raise serializers.ValidationError({"password": list(exc.messages)}) from exc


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


class AccountSerializer(serializers.ModelSerializer):
    """Account management read shape. Never carries a password."""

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
            "is_active",
            "last_login",
            "date_joined",
        ]
        read_only_fields = fields


class AccountFilterSerializer(StaffFilterSerializer):
    health_center = serializers.IntegerField(required=False, min_value=1)
    is_active = serializers.ChoiceField(choices=["true", "false"], required=False)

    def validate_is_active(self, value: str) -> bool:
        return value == "true"


class AccountCreateSerializer(serializers.ModelSerializer):
    role = serializers.ChoiceField(choices=MANAGEABLE_ROLE_CHOICES)
    health_center = serializers.PrimaryKeyRelatedField(
        queryset=HealthCenter.objects.filter(is_active=True)
    )
    password = serializers.CharField(
        max_length=128,
        trim_whitespace=False,
        write_only=True,
    )

    class Meta:
        model = User
        fields = [
            "username",
            "email",
            "first_name",
            "last_name",
            "role",
            "health_center",
            "password",
        ]
        extra_kwargs = {
            "first_name": {"required": True, "allow_blank": False},
            "last_name": {"required": True, "allow_blank": False},
        }

    def validate_username(self, value: str) -> str:
        if User.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError("A user with that username already exists.")
        return value

    def validate_email(self, value: str) -> str:
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("A user with that email already exists.")
        return value

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        candidate = User(
            username=attrs["username"],
            email=attrs["email"],
            first_name=attrs["first_name"],
            last_name=attrs["last_name"],
        )
        validate_new_password(attrs["password"], candidate)
        return attrs

    def create(self, validated_data: dict[str, Any]) -> User:
        return services.create_account(
            request=self.context["request"],
            data=validated_data,
        )


class AccountUpdateSerializer(serializers.ModelSerializer):
    role = serializers.ChoiceField(choices=MANAGEABLE_ROLE_CHOICES, required=False)

    class Meta:
        model = User
        fields = ["first_name", "last_name", "email", "role"]
        extra_kwargs = {
            "first_name": {"required": False, "allow_blank": False},
            "last_name": {"required": False, "allow_blank": False},
            "email": {"required": False},
        }

    def validate_email(self, value: str) -> str:
        taken = User.objects.filter(email__iexact=value).exclude(pk=self.instance.pk)
        if taken.exists():
            raise serializers.ValidationError("A user with that email already exists.")
        return value

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        errors = {
            field: f"{label} cannot be changed here."
            for field, label in IMMUTABLE_UPDATE_FIELDS.items()
            if field in self.initial_data
        }
        if errors:
            raise serializers.ValidationError(errors)
        return attrs

    def update(self, instance: User, validated_data: dict[str, Any]) -> User:
        return services.update_account(
            request=self.context["request"],
            user=instance,
            data=validated_data,
        )


class AccountPasswordResetSerializer(serializers.Serializer):
    """Needs `context["account"]`: the target, for similarity validation."""

    password = serializers.CharField(
        max_length=128,
        trim_whitespace=False,
        write_only=True,
    )

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        validate_new_password(attrs["password"], self.context["account"])
        return attrs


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
