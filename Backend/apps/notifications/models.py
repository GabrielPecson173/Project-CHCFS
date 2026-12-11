import uuid
from datetime import time

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

SUBJECT_MAX_LENGTH = 150
BODY_MAX_LENGTH = 1000
REMINDER_MAX_HOURS = 168


class MessageTemplate(models.Model):
    """Saved wording. health_center null means global. No row means built-in."""

    class Kind(models.TextChoices):
        BOOKING_NOTICE = "booking_notice", "Booking notice"
        FIRST_REMINDER = "first_reminder", "First reminder"
        SECOND_REMINDER = "second_reminder", "Second reminder"
        REPLY = "reply", "Staff reply"
        MANUAL = "manual", "Manual message"

    health_center = models.ForeignKey(
        "health_centers.HealthCenter",
        on_delete=models.PROTECT,
        related_name="message_templates",
        null=True,
        blank=True,
    )
    kind = models.CharField(max_length=20, choices=Kind)
    channel = models.CharField(
        max_length=10, choices=[("sms", "SMS"), ("email", "Email")]
    )
    language = models.CharField(
        max_length=5, choices=[("en", "English"), ("fil", "Filipino")]
    )
    # Email only. Blank for SMS.
    subject = models.CharField(max_length=SUBJECT_MAX_LENGTH, blank=True)
    body = models.TextField(max_length=BODY_MAX_LENGTH)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "message_templates"
        ordering = ["health_center_id", "kind", "channel", "language"]
        constraints = [
            models.UniqueConstraint(
                fields=["health_center", "kind", "channel", "language"],
                condition=models.Q(health_center__isnull=False),
                name="message_templates_center_unique",
            ),
            models.UniqueConstraint(
                fields=["kind", "channel", "language"],
                condition=models.Q(health_center__isnull=True),
                name="message_templates_global_unique",
            ),
        ]

    def __str__(self) -> str:
        scope = self.health_center_id or "global"
        return f"{scope} {self.kind} {self.channel} {self.language}"


class SystemSettings(models.Model):
    """Notification schedule. health_center null means global."""

    health_center = models.OneToOneField(
        "health_centers.HealthCenter",
        on_delete=models.PROTECT,
        related_name="notification_settings",
        null=True,
        blank=True,
    )
    booking_notice_enabled = models.BooleanField(default=True)
    first_reminder_enabled = models.BooleanField(default=True)
    first_reminder_hours = models.PositiveSmallIntegerField(
        default=48,
        validators=[MinValueValidator(1), MaxValueValidator(REMINDER_MAX_HOURS)],
    )
    second_reminder_enabled = models.BooleanField(default=True)
    second_reminder_hours = models.PositiveSmallIntegerField(
        default=24,
        validators=[MinValueValidator(1), MaxValueValidator(REMINDER_MAX_HOURS)],
    )
    # Local time. Messages only go out inside this window.
    send_window_start = models.TimeField(default=time(8, 0))
    send_window_end = models.TimeField(default=time(20, 0))
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "system_settings"
        verbose_name_plural = "system settings"
        constraints = [
            # OneToOne allows many NULLs. Keep one global row.
            models.UniqueConstraint(
                models.Value(1),
                condition=models.Q(health_center__isnull=True),
                name="system_settings_one_global",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    first_reminder_hours__gt=models.F("second_reminder_hours")
                ),
                name="system_settings_reminder_order",
            ),
            models.CheckConstraint(
                condition=models.Q(send_window_start__lt=models.F("send_window_end")),
                name="system_settings_window_order",
            ),
        ]

    def __str__(self) -> str:
        return f"settings: {self.health_center_id or 'global'}"


def new_reference() -> str:
    """Our own unique message id. Sent to the provider, used to match reports."""
    return f"chcfs-{uuid.uuid4().hex}"


class Notification(models.Model):
    """One outgoing message. Rows are the queue, the retry state and the history."""

    class Status(models.TextChoices):
        QUEUED = "queued", "Queued"
        SENDING = "sending", "Sending"
        SENT = "sent", "Sent"
        DELIVERED = "delivered", "Delivered"
        FAILED = "failed", "Failed"
        CANCELLED = "cancelled", "Cancelled"

    class Channel(models.TextChoices):
        SMS = "sms", "SMS"
        EMAIL = "email", "Email"

    health_center = models.ForeignKey(
        "health_centers.HealthCenter",
        on_delete=models.PROTECT,
        related_name="notifications",
    )
    patient = models.ForeignKey(
        "patients.Patient",
        on_delete=models.PROTECT,
        related_name="notifications",
    )
    appointment = models.ForeignKey(
        "appointments.Appointment",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="notifications",
    )
    # Set when this message answers a patient's text.
    in_reply_to = models.ForeignKey(
        "InboundMessage",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="replies",
    )
    # Set for manual messages: the staff user who wrote and sent it.
    sent_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    conversation = models.ForeignKey(
        "Conversation",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="notifications",
    )
    # Manual message sent outside the send window. Reason is required.
    urgent_override = models.BooleanField(default=False)
    override_reason = models.CharField(max_length=255, blank=True)
    kind = models.CharField(max_length=20, choices=MessageTemplate.Kind)
    channel = models.CharField(max_length=10, choices=Channel)
    # Snapshots. Later patient or template edits do not change what was sent.
    recipient = models.CharField(max_length=254)
    recipient_name = models.CharField(max_length=150, blank=True)
    subject = models.CharField(max_length=SUBJECT_MAX_LENGTH, blank=True)
    body = models.TextField()

    status = models.CharField(
        max_length=10, choices=Status, default=Status.QUEUED
    )
    attempts = models.PositiveSmallIntegerField(default=0)
    # Not picked up before this time. Moves forward on retry.
    next_attempt_at = models.DateTimeField(default=timezone.now)
    # Set while status is sending. Detects a worker that died mid-send.
    locked_at = models.DateTimeField(null=True, blank=True)
    last_error = models.CharField(max_length=255, blank=True)

    reference = models.CharField(
        max_length=64, unique=True, default=new_reference, editable=False
    )
    # Optional. Same key twice means the same message. Null means no dedup.
    dedupe_key = models.CharField(
        max_length=100, unique=True, null=True, blank=True, default=None
    )
    provider = models.CharField(max_length=20, blank=True)
    provider_message_id = models.CharField(max_length=100, blank=True, db_index=True)

    sent_at = models.DateTimeField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    failed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "notifications"
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(
                fields=["status", "next_attempt_at"], name="notifications_due_idx"
            ),
            models.Index(
                fields=["health_center", "-created_at"],
                name="notifications_center_idx",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.pk} {self.kind} {self.channel} {self.status}"


class NotificationRead(models.Model):
    """One user has read one notification. No row means unread."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+"
    )
    notification = models.ForeignKey(
        Notification, on_delete=models.CASCADE, related_name="+"
    )
    read_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "notification_reads"
        constraints = [
            models.UniqueConstraint(
                fields=["user", "notification"], name="notification_reads_unique"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.user_id} read {self.notification_id}"


class InboundEvent(models.Model):
    """One provider webhook call, kept once. The unique key stops repeats."""

    class Outcome(models.TextChoices):
        MATCHED = "matched", "Matched"
        UNMATCHED = "unmatched", "Unmatched"
        STORED = "stored", "Stored"
        IGNORED = "ignored", "Ignored"

    provider = models.CharField(max_length=20)
    # Provider event id, or a hash of the event when the provider sends none.
    event_id = models.CharField(max_length=100)
    event_type = models.CharField(max_length=40)
    outcome = models.CharField(
        max_length=12, choices=Outcome, default=Outcome.IGNORED
    )
    # Kept only for inbound messages. Delivery reports store nothing.
    payload = models.JSONField(default=dict, blank=True)
    notification = models.ForeignKey(
        Notification,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="inbound_events",
    )
    received_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "inbound_events"
        ordering = ["-received_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["provider", "event_id"], name="inbound_events_unique"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.provider} {self.event_type} {self.outcome}"


class InboundMessage(models.Model):
    """One text from a patient. Inbox row. The event row keeps the dedup key."""

    event = models.OneToOneField(
        InboundEvent, on_delete=models.CASCADE, related_name="message"
    )
    # Null when the sender matches no patient, or patients of several centers.
    health_center = models.ForeignKey(
        "health_centers.HealthCenter",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="inbound_messages",
    )
    # Set only when exactly one active patient has this number.
    patient = models.ForeignKey(
        "patients.Patient",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="inbound_messages",
    )
    # +639XXXXXXXXX, or the raw sender when it is not a PH mobile.
    phone = models.CharField(max_length=30)
    channel = models.CharField(
        max_length=10, choices=Notification.Channel, default=Notification.Channel.SMS
    )
    conversation = models.ForeignKey(
        "Conversation",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="inbound_messages",
    )
    body = models.TextField()
    received_at = models.DateTimeField(default=timezone.now)
    is_opt_out = models.BooleanField(default=False)
    read_at = models.DateTimeField(null=True, blank=True)
    read_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "inbound_messages"
        ordering = ["-received_at", "-id"]
        indexes = [
            models.Index(
                fields=["health_center", "-received_at"], name="inbound_center_idx"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.pk} {self.phone}"


class SmsLine(models.Model):
    """One inbound SMS identity. A null center means shared line."""

    key = models.CharField(max_length=50, unique=True)
    provider = models.CharField(max_length=20, default="smsgate")
    number = models.CharField(max_length=30, blank=True)
    health_center = models.ForeignKey(
        "health_centers.HealthCenter",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="sms_lines",
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "sms_lines"
        ordering = ["key"]

    def __str__(self) -> str:
        return self.key


class Conversation(models.Model):
    """One SMS or email thread with one contact on one configured line."""

    class Channel(models.TextChoices):
        SMS = "sms", "SMS"
        EMAIL = "email", "Email"

    class Direction(models.TextChoices):
        INBOUND = "inbound", "Inbound"
        OUTBOUND = "outbound", "Outbound"

    health_center = models.ForeignKey(
        "health_centers.HealthCenter",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="conversations",
    )
    line = models.ForeignKey(
        SmsLine,
        on_delete=models.PROTECT,
        related_name="conversations",
    )
    channel = models.CharField(max_length=10, choices=Channel, default=Channel.SMS)
    patient = models.ForeignKey(
        "patients.Patient",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="conversations",
    )
    contact_phone = models.CharField(max_length=30, blank=True)
    contact_email = models.EmailField(blank=True)
    subject = models.CharField(max_length=SUBJECT_MAX_LENGTH, blank=True)
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_conversations",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_conversations",
    )
    last_message_at = models.DateTimeField(null=True, blank=True)
    last_preview = models.TextField(blank=True)
    last_direction = models.CharField(
        max_length=10, choices=Direction, blank=True
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "conversations"
        ordering = ["-last_message_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["line", "contact_phone"],
                condition=models.Q(channel="sms"),
                name="conversations_line_phone_sms_unique",
            ),
        ]
        indexes = [
            models.Index(
                fields=["health_center", "assigned_to", "-last_message_at"],
                name="conversations_owner_idx",
            ),
            models.Index(
                fields=["line", "channel", "-last_message_at"],
                name="conversations_line_idx",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.channel}:{self.contact_phone or self.contact_email}"


class ConversationTransfer(models.Model):
    conversation = models.ForeignKey(
        Conversation, on_delete=models.CASCADE, related_name="transfers"
    )
    from_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    to_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    transferred_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    reason = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "conversation_transfers"
        ordering = ["created_at", "id"]


class ConversationRead(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="conversation_reads",
    )
    conversation = models.ForeignKey(
        Conversation, on_delete=models.CASCADE, related_name="reads"
    )
    last_read_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "conversation_reads"
        constraints = [
            models.UniqueConstraint(
                fields=["user", "conversation"],
                name="conversation_reads_user_unique",
            ),
        ]


class ConversationReview(models.Model):
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="conversation_reviews",
    )
    conversation = models.ForeignKey(
        Conversation, on_delete=models.CASCADE, related_name="reviews"
    )
    reason = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "conversation_reviews"
        ordering = ["-created_at", "-id"]
