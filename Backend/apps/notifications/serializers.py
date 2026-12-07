from rest_framework import serializers

from apps.notifications.models import (
    BODY_MAX_LENGTH,
    SUBJECT_MAX_LENGTH,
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
