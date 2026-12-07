from rest_framework import serializers

from apps.notifications.models import (
    BODY_MAX_LENGTH,
    SUBJECT_MAX_LENGTH,
    MessageTemplate,
    Notification,
    SystemSettings,
)
from apps.notifications.services import SETTINGS_FIELDS


class SystemSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = SystemSettings
        fields = [*SETTINGS_FIELDS, "updated_at"]
        read_only_fields = fields


class SystemSettingsWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = SystemSettings
        fields = list(SETTINGS_FIELDS)


class TemplateSerializer(serializers.Serializer):
    kind = serializers.CharField(read_only=True)
    channel = serializers.CharField(read_only=True)
    language = serializers.CharField(read_only=True)
    subject = serializers.CharField(read_only=True)
    body = serializers.CharField(read_only=True)
    source = serializers.CharField(read_only=True)
    updated_at = serializers.DateTimeField(read_only=True, allow_null=True)


class TemplateWriteSerializer(serializers.Serializer):
    subject = serializers.CharField(
        max_length=SUBJECT_MAX_LENGTH, allow_blank=True, required=False, default=""
    )
    body = serializers.CharField(max_length=BODY_MAX_LENGTH)


class NotificationSerializer(serializers.ModelSerializer):
    health_center_name = serializers.CharField(
        source="health_center.name", read_only=True
    )

    class Meta:
        model = Notification
        fields = [
            "id",
            "patient",
            "recipient_name",
            "recipient",
            "health_center_name",
            "kind",
            "channel",
            "subject",
            "body",
            "status",
            "attempts",
            "next_attempt_at",
            "last_error",
            "sent_at",
            "delivered_at",
            "failed_at",
            "created_at",
        ]
        read_only_fields = fields


class NotificationFilterSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=Notification.Status.choices, required=False)
    channel = serializers.ChoiceField(choices=Notification.Channel.choices, required=False)
    kind = serializers.ChoiceField(choices=MessageTemplate.Kind.choices, required=False)
    search = serializers.CharField(max_length=100, required=False, allow_blank=True)
