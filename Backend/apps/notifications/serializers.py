from rest_framework import serializers

from apps.notifications.models import (
    BODY_MAX_LENGTH,
    SUBJECT_MAX_LENGTH,
    InboundMessage,
    MessageTemplate,
    Notification,
    SystemSettings,
)
from apps.notifications.inbox import REPLY_MAX_LENGTH
from apps.notifications.manual import OVERRIDE_REASON_MAX_LENGTH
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
    sent_by_name = serializers.SerializerMethodField()

    class Meta:
        model = Notification
        fields = [
            "id",
            "patient",
            "recipient_name",
            "recipient",
            "health_center_name",
            "sent_by_name",
            "urgent_override",
            "override_reason",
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

    def get_sent_by_name(self, obj: Notification) -> str:
        user = obj.sent_by
        return (user.get_full_name() or user.get_username()) if user else ""


class NotificationFeedSerializer(NotificationSerializer):
    is_read = serializers.BooleanField(read_only=True)

    class Meta(NotificationSerializer.Meta):
        fields = [*NotificationSerializer.Meta.fields, "is_read"]
        read_only_fields = fields


class NotificationFilterSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=Notification.Status.choices, required=False)
    channel = serializers.ChoiceField(choices=Notification.Channel.choices, required=False)
    kind = serializers.ChoiceField(choices=MessageTemplate.Kind.choices, required=False)
    search = serializers.CharField(max_length=100, required=False, allow_blank=True)


class InboundMessageSerializer(serializers.ModelSerializer):
    patient_name = serializers.SerializerMethodField()
    health_center_name = serializers.SerializerMethodField()
    is_read = serializers.SerializerMethodField()
    can_reply = serializers.SerializerMethodField()

    class Meta:
        model = InboundMessage
        fields = [
            "id",
            "patient",
            "patient_name",
            "health_center_name",
            "phone",
            "body",
            "received_at",
            "is_opt_out",
            "is_read",
            "can_reply",
        ]
        read_only_fields = fields

    def get_patient_name(self, obj: InboundMessage) -> str:
        return obj.patient.full_name if obj.patient else ""

    def get_health_center_name(self, obj: InboundMessage) -> str:
        return obj.health_center.name if obj.health_center else ""

    def get_is_read(self, obj: InboundMessage) -> bool:
        return obj.read_at is not None

    def get_can_reply(self, obj: InboundMessage) -> bool:
        """Data rule only. Role is checked by the endpoint."""
        patient = obj.patient
        if patient is None or not patient.is_active:
            return False
        preference = getattr(patient, "preference", None)
        return preference is None or preference.consent_status != "declined"


class InboundMessageDetailSerializer(InboundMessageSerializer):
    replies = serializers.SerializerMethodField()

    class Meta(InboundMessageSerializer.Meta):
        fields = [*InboundMessageSerializer.Meta.fields, "replies"]
        read_only_fields = fields

    def get_replies(self, obj: InboundMessage) -> list[dict]:
        rows = obj.replies.select_related("health_center", "sent_by").order_by("created_at", "id")
        return NotificationSerializer(rows, many=True).data


class InboxFilterSerializer(serializers.Serializer):
    unread = serializers.BooleanField(required=False, allow_null=True, default=None)
    search = serializers.CharField(max_length=100, required=False, allow_blank=True)


class InboxReplySerializer(serializers.Serializer):
    body = serializers.CharField(max_length=REPLY_MAX_LENGTH)


class ManualMessageSerializer(serializers.Serializer):
    patient = serializers.IntegerField(min_value=1)
    channel = serializers.ChoiceField(choices=Notification.Channel.choices)
    subject = serializers.CharField(
        max_length=SUBJECT_MAX_LENGTH, allow_blank=True, required=False, default=""
    )
    body = serializers.CharField(max_length=BODY_MAX_LENGTH)
    urgent = serializers.BooleanField(required=False, default=False)
    reason = serializers.CharField(
        max_length=OVERRIDE_REASON_MAX_LENGTH,
        allow_blank=True,
        required=False,
        default="",
    )
