"""Rules for whether an appointment message may be queued or sent."""

from datetime import datetime
from typing import Final

from apps.appointments.models import Appointment
from apps.notifications.models import Notification
from apps.patients.models import PatientPreference

OPEN_STATUSES: Final = (Appointment.Status.SCHEDULED, Appointment.Status.CONFIRMED)
KEY_PREFIX: Final = "appt:"


def appointment_key(appointment: Appointment, kind: str) -> str:
    """One message per appointment, kind and appointment time."""
    when = int(appointment.scheduled_at.timestamp())
    return f"{KEY_PREFIX}{appointment.pk}:{kind}:{when}"


def contact_preference(appointment: Appointment) -> PatientPreference | None:
    """Preference row when this patient may be contacted now, else None."""
    if not (appointment.patient.is_active and appointment.health_center.is_active):
        return None
    # Fresh query: consent may have changed since the patient was loaded.
    return PatientPreference.objects.filter(
        patient_id=appointment.patient_id,
        consent_status=PatientPreference.Consent.GRANTED,
    ).first()


def is_outdated(row: Notification, *, now: datetime) -> bool:
    """True when a scheduled appointment message must no longer go out.

    Rows not created by the scheduler are never outdated.
    """
    if not (row.dedupe_key or "").startswith(KEY_PREFIX):
        return False
    appointment = (
        Appointment.objects.select_related("patient", "health_center")
        .filter(pk=row.appointment_id)
        .first()
    )
    return (
        appointment is None
        or appointment.status not in OPEN_STATUSES
        or appointment.scheduled_at <= now
        or appointment_key(appointment, row.kind) != row.dedupe_key
        or contact_preference(appointment) is None
    )
