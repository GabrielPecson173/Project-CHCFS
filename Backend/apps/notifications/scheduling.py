"""Booking notices and reminders for appointments.

The booking notice is queued when the appointment is booked or moved. Reminders
are queued by the worker when they fall due, so they use the consent, settings
and wording of that moment.
"""

import logging
from datetime import datetime, timedelta

from django.utils import timezone

from apps.appointments.models import Appointment
from apps.notifications.eligibility import (
    OPEN_STATUSES,
    appointment_key,
    contact_preference,
)
from apps.notifications.models import (
    REMINDER_MAX_HOURS,
    SUBJECT_MAX_LENGTH,
    MessageTemplate,
    Notification,
    SystemSettings,
)
from apps.notifications.queue import cancel_queued, enqueue
from apps.notifications.rendering import render_text
from apps.notifications.selectors import get_settings, get_template
from apps.patients.models import PatientPreference

logger = logging.getLogger(__name__)

Kind = MessageTemplate.Kind


def message_context(appointment: Appointment) -> dict[str, str]:
    """Placeholder values. Never add notes or other clinical details."""
    patient = appointment.patient
    center = appointment.health_center
    local = timezone.localtime(appointment.scheduled_at)
    return {
        "patient_name": patient.full_name,
        "first_name": patient.first_name,
        "appointment_type": appointment.appointment_type.name,
        "date": f"{local:%b} {local.day}, {local.year}",
        "time": f"{local.hour % 12 or 12}:{local:%M} {'AM' if local.hour < 12 else 'PM'}",
        "health_center": center.name,
        "center_contact": center.contact_number,
        "instructions": appointment.appointment_type.instructions,
    }


def queue_appointment_message(
    appointment: Appointment, *, kind: str
) -> Notification | None:
    """Queue one message. None when not allowed, no address, or already queued."""
    preference = contact_preference(appointment)
    if preference is None:
        return None
    channel = preference.preferred_channel
    patient = appointment.patient
    recipient = (
        patient.contact_number
        if channel == PatientPreference.Channel.SMS
        else patient.email
    )
    if not recipient:
        return None

    template = get_template(
        appointment.health_center,
        kind=kind,
        channel=channel,
        language=preference.language,
    )
    context = message_context(appointment)
    row, created = enqueue(
        health_center=appointment.health_center,
        patient=patient,
        appointment=appointment,
        kind=kind,
        channel=channel,
        recipient=recipient,
        recipient_name=patient.full_name[:150],
        subject=render_text(template.subject, context)[:SUBJECT_MAX_LENGTH],
        body=render_text(template.body, context),
        dedupe_key=appointment_key(appointment, kind),
    )
    return row if created else None


def queue_booking_notice(appointment: Appointment) -> Notification | None:
    settings, _ = get_settings(appointment.health_center)
    if (
        not settings.booking_notice_enabled
        or appointment.status not in OPEN_STATUSES
        or appointment.scheduled_at <= timezone.now()
    ):
        return None
    return queue_appointment_message(appointment, kind=Kind.BOOKING_NOTICE)


def reset_appointment_messages(appointment: Appointment) -> None:
    """Call when the appointment time changes. Then queue a new booking notice."""
    cancel_queued(appointment=appointment)
    # Free the keys so moving back to an earlier time notifies again.
    # A row being sent keeps its key for the send-time check.
    Notification.objects.filter(appointment=appointment).exclude(
        status=Notification.Status.SENDING
    ).update(dedupe_key=None, updated_at=timezone.now())


def due_reminder(
    appointment: Appointment, settings: SystemSettings, *, now: datetime
) -> str | None:
    """The reminder to send now, if any.

    Only the latest due one counts. None when the appointment was booked after
    that reminder time.
    """
    reminders = (
        # Closest to the appointment first.
        (Kind.SECOND_REMINDER, settings.second_reminder_enabled, settings.second_reminder_hours),
        (Kind.FIRST_REMINDER, settings.first_reminder_enabled, settings.first_reminder_hours),
    )
    for kind, enabled, hours in reminders:
        due_at = appointment.scheduled_at - timedelta(hours=hours)
        if enabled and due_at <= now:
            return kind if appointment.created_at <= due_at else None
    return None


def schedule_reminders(*, now: datetime | None = None) -> int:
    """Queue every reminder that is due. Safe to repeat. Returns how many."""
    now = now or timezone.now()
    appointments = list(
        Appointment.objects.select_related(
            "patient", "health_center", "appointment_type"
        ).filter(
            status__in=OPEN_STATUSES,
            scheduled_at__gt=now,
            scheduled_at__lte=now + timedelta(hours=REMINDER_MAX_HOURS),
            patient__is_active=True,
            patient__preference__consent_status=PatientPreference.Consent.GRANTED,
            health_center__is_active=True,
        )
    )
    existing = set(
        Notification.objects.filter(
            appointment__in=appointments, dedupe_key__isnull=False
        ).values_list("dedupe_key", flat=True)
    )

    by_center: dict[int, SystemSettings] = {}
    count = 0
    for appointment in appointments:
        center_id = appointment.health_center_id
        if center_id not in by_center:
            by_center[center_id], _ = get_settings(appointment.health_center)
        kind = due_reminder(appointment, by_center[center_id], now=now)
        if kind is None or appointment_key(appointment, kind) in existing:
            continue
        try:
            count += queue_appointment_message(appointment, kind=kind) is not None
        except Exception:  # noqa: BLE001 - one bad row must not stop the rest
            logger.exception("Could not queue reminder for appointment %s", appointment.pk)
    return count
