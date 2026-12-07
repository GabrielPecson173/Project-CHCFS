from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction

from apps.accounts.models import User
from apps.health_centers.models import HealthCenter
from apps.notifications.models import MessageTemplate, SystemSettings
from apps.notifications.rendering import PLACEHOLDERS, unknown_placeholders
from apps.notifications.selectors import get_settings

SETTINGS_FIELDS = (
    "booking_notice_enabled",
    "first_reminder_enabled",
    "first_reminder_hours",
    "second_reminder_enabled",
    "second_reminder_hours",
    "send_window_start",
    "send_window_end",
)


def _placeholder_error(text: str) -> str | None:
    unknown = unknown_placeholders(text)
    if not unknown:
        return None
    bad = ", ".join(f"{{{name}}}" for name in unknown)
    allowed = ", ".join(f"{{{name}}}" for name in PLACEHOLDERS)
    return f"Unknown placeholder: {bad}. Allowed: {allowed}."


@transaction.atomic
def save_template(
    *,
    health_center: HealthCenter | None,
    kind: str,
    channel: str,
    language: str,
    subject: str,
    body: str,
    updated_by: User,
) -> tuple[MessageTemplate, bool]:
    """Upsert one template in a scope. Returns the row and whether it is new."""
    subject = subject.strip() if channel == "email" else ""
    body = body.strip()

    errors: dict[str, str] = {}
    if channel == "email" and not subject:
        errors["subject"] = "Subject is required for email."
    elif message := _placeholder_error(subject):
        errors["subject"] = message
    if not body:
        errors["body"] = "Message is required."
    elif message := _placeholder_error(body):
        errors["body"] = message
    if errors:
        raise ValidationError(errors)

    return MessageTemplate.objects.update_or_create(
        health_center=health_center,
        kind=kind,
        channel=channel,
        language=language,
        defaults={"subject": subject, "body": body, "updated_by": updated_by},
    )


@transaction.atomic
def save_settings(
    *,
    health_center: HealthCenter | None,
    updated_by: User,
    values: dict[str, Any],
) -> tuple[SystemSettings, bool, list[str]]:
    """Upsert one scope. Returns the row, whether new, and changed field names."""
    row = (
        SystemSettings.objects.select_for_update()
        .filter(health_center=health_center)
        .first()
    )
    created = row is None
    if row is None:
        inherited, _ = get_settings(health_center)
        row = SystemSettings(
            health_center=health_center,
            **{name: getattr(inherited, name) for name in SETTINGS_FIELDS},
        )

    changed = [name for name, value in values.items() if getattr(row, name) != value]
    for name in changed:
        setattr(row, name, values[name])

    errors: dict[str, str] = {}
    if row.first_reminder_hours <= row.second_reminder_hours:
        errors["first_reminder_hours"] = (
            "First reminder must be earlier than the second (more hours)."
        )
    if row.send_window_start >= row.send_window_end:
        errors["send_window_end"] = "End time must be after start time."
    if errors:
        raise ValidationError(errors)

    if created or changed:
        row.updated_by = updated_by
        row.full_clean(validate_unique=False, validate_constraints=False)
        row.save()
    return row, created, changed
