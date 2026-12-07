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
