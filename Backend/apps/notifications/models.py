from datetime import time

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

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
