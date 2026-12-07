from datetime import datetime
from typing import Final

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.appointments.models import Appointment, AppointmentType
from apps.follow_ups.services import create_missed_follow_up
from apps.health_centers.models import HealthCenter
from apps.notifications.queue import cancel_queued
from apps.notifications.scheduling import (
    queue_booking_notice,
    reset_appointment_messages,
)
from apps.patients.models import Patient

Status = Appointment.Status

STAFF_ROLES: Final = frozenset(
    {User.Role.NURSE_MIDWIFE, User.Role.HEALTH_CENTER_ADMIN}
)
# Only these can be edited.
OPEN_STATUSES: Final = frozenset({Status.SCHEDULED, Status.CONFIRMED})
# Missed appointments can be rescheduled. Other closed ones cannot.
RESCHEDULABLE_STATUSES: Final = OPEN_STATUSES | {Status.MISSED}
# Direct status changes. RESCHEDULED is never set here, only by
# reschedule_appointment. Statuses missing as keys are terminal.
STATUS_TRANSITIONS: Final[dict[str, frozenset[str]]] = {
    Status.SCHEDULED: frozenset(
        {Status.CONFIRMED, Status.COMPLETED, Status.MISSED, Status.CANCELLED}
    ),
    Status.CONFIRMED: frozenset(
        {Status.COMPLETED, Status.MISSED, Status.CANCELLED}
    ),
}


class _Unset:
    """Marks an argument as not provided, so None stays a real value."""

    __slots__ = ()

    def __repr__(self) -> str:
        return "UNSET"


UNSET: Final = _Unset()


# --- Appointment types ---------------------------------------------------


@transaction.atomic
def create_appointment_type(
    *,
    health_center: HealthCenter,
    name: str,
    duration_minutes: int = 30,
    instructions: str = "",
    is_active: bool = True,
) -> AppointmentType:
    name = name.strip()
    errors: dict[str, str] = {}
    if not name:
        errors["name"] = "Name is required."
    elif AppointmentType.objects.filter(
        health_center=health_center, name__iexact=name
    ).exists():
        errors["name"] = "An appointment type with this name already exists."
    if duration_minutes <= 0:
        errors["duration_minutes"] = "Duration must be greater than zero."
    if errors:
        raise ValidationError(errors)

    appointment_type = AppointmentType(
        health_center=health_center,
        name=name,
        duration_minutes=duration_minutes,
        instructions=instructions.strip(),
        is_active=is_active,
    )
    appointment_type.full_clean(validate_unique=False, validate_constraints=False)
    appointment_type.save()
    return appointment_type


@transaction.atomic
def update_appointment_type(
    appointment_type: AppointmentType,
    *,
    name: str | _Unset = UNSET,
    duration_minutes: int | _Unset = UNSET,
    instructions: str | _Unset = UNSET,
    is_active: bool | _Unset = UNSET,
) -> tuple[AppointmentType, list[str]]:
    """Apply changes. Returns the type and the names of fields that changed."""
    locked = AppointmentType.objects.select_for_update().get(pk=appointment_type.pk)
    errors: dict[str, str] = {}
    changes: dict[str, object] = {}

    if not isinstance(name, _Unset):
        name = name.strip()
        if not name:
            errors["name"] = "Name is required."
        elif (
            AppointmentType.objects.filter(
                health_center_id=locked.health_center_id, name__iexact=name
            )
            .exclude(pk=locked.pk)
            .exists()
        ):
            errors["name"] = "An appointment type with this name already exists."
        elif name != locked.name:
            changes["name"] = name
    if not isinstance(duration_minutes, _Unset):
        if duration_minutes <= 0:
            errors["duration_minutes"] = "Duration must be greater than zero."
        elif duration_minutes != locked.duration_minutes:
            changes["duration_minutes"] = duration_minutes
    if not isinstance(instructions, _Unset):
        if instructions.strip() != locked.instructions:
            changes["instructions"] = instructions.strip()
    if not isinstance(is_active, _Unset) and is_active != locked.is_active:
        changes["is_active"] = is_active
    if errors:
        raise ValidationError(errors)
    if not changes:
        return locked, []

    for field, value in changes.items():
        setattr(locked, field, value)
    locked.full_clean(validate_unique=False, validate_constraints=False)
    locked.save(update_fields=[*changes, "updated_at"])
    return locked, list(changes)


# --- Appointments --------------------------------------------------------


def _type_errors(
    appointment_type: AppointmentType, health_center_id: int
) -> dict[str, str]:
    if appointment_type.health_center_id != health_center_id:
        return {
            "appointment_type": "Appointment type belongs to a different health center."
        }
    if not appointment_type.is_active:
        return {"appointment_type": "Appointment type is inactive."}
    return {}


def _staff_errors(staff: User | None, health_center_id: int) -> dict[str, str]:
    if staff is None:
        return {}
    if (
        not staff.is_active
        or staff.role not in STAFF_ROLES
        or staff.health_center_id != health_center_id
    ):
        return {
            "assigned_staff": (
                "Assigned staff must be an active nurse/midwife or health "
                "center admin of the same health center."
            )
        }
    return {}


def _future_errors(scheduled_at: datetime) -> dict[str, str]:
    if scheduled_at <= timezone.now():
        return {"scheduled_at": "Appointment must be scheduled in the future."}
    return {}


def _lock(appointment: Appointment) -> Appointment:
    return Appointment.objects.select_for_update().get(pk=appointment.pk)


@transaction.atomic
def create_appointment(
    *,
    patient: Patient,
    appointment_type: AppointmentType,
    scheduled_at: datetime,
    assigned_staff: User | None = None,
    notes: str = "",
    created_by: User | None = None,
) -> Appointment:
    health_center_id = patient.health_center_id
    errors: dict[str, str] = {}
    if not patient.is_active:
        errors["patient"] = "Patient is inactive."
    errors |= _type_errors(appointment_type, health_center_id)
    errors |= _staff_errors(assigned_staff, health_center_id)
    errors |= _future_errors(scheduled_at)
    if errors:
        raise ValidationError(errors)

    appointment = Appointment(
        patient=patient,
        health_center_id=health_center_id,
        appointment_type=appointment_type,
        scheduled_at=scheduled_at,
        status=Status.SCHEDULED,
        assigned_staff=assigned_staff,
        notes=notes.strip(),
        created_by=created_by,
    )
    appointment.full_clean(validate_unique=False, validate_constraints=False)
    appointment.save()
    queue_booking_notice(appointment)
    return appointment


@transaction.atomic
def update_appointment(
    appointment: Appointment,
    *,
    appointment_type: AppointmentType | _Unset = UNSET,
    scheduled_at: datetime | _Unset = UNSET,
    assigned_staff: User | None | _Unset = UNSET,
    notes: str | _Unset = UNSET,
) -> tuple[Appointment, list[str]]:
    """Edit an open appointment. Returns it and the names of fields that changed.

    No future-date rule here. Patient and health center never change.
    """
    locked = _lock(appointment)
    if locked.status not in OPEN_STATUSES:
        raise ValidationError(
            "Only scheduled or confirmed appointments can be edited."
        )

    errors: dict[str, str] = {}
    changes: dict[str, object] = {}

    if (
        not isinstance(appointment_type, _Unset)
        and appointment_type.pk != locked.appointment_type_id
    ):
        errors |= _type_errors(appointment_type, locked.health_center_id)
        changes["appointment_type"] = appointment_type
    if not isinstance(scheduled_at, _Unset) and scheduled_at != locked.scheduled_at:
        changes["scheduled_at"] = scheduled_at
    if not isinstance(assigned_staff, _Unset):
        staff_id = assigned_staff.pk if assigned_staff else None
        if staff_id != locked.assigned_staff_id:
            errors |= _staff_errors(assigned_staff, locked.health_center_id)
            changes["assigned_staff"] = assigned_staff
    if not isinstance(notes, _Unset) and notes.strip() != locked.notes:
        changes["notes"] = notes.strip()
    if errors:
        raise ValidationError(errors)
    if not changes:
        return locked, []

    for field, value in changes.items():
        setattr(locked, field, value)
    locked.full_clean(validate_unique=False, validate_constraints=False)
    locked.save(update_fields=[*changes, "updated_at"])
    if "scheduled_at" in changes:
        reset_appointment_messages(locked)
        queue_booking_notice(locked)
    return locked, list(changes)


@transaction.atomic
def change_status(
    appointment: Appointment, *, status: str, changed_by: User | None = None
) -> Appointment:
    """Marking MISSED also creates a follow-up task if none exists.

    The returned appointment has `created_follow_up`: the new task or None.
    """
    locked = _lock(appointment)
    if status not in Status.values:
        raise ValidationError({"status": "Invalid status."})
    if status not in STATUS_TRANSITIONS.get(locked.status, frozenset()):
        raise ValidationError(
            {
                "status": (
                    f"Cannot change status from {locked.get_status_display()} "
                    f"to {Status(status).label}."
                )
            }
        )
    locked.status = status
    locked.save(update_fields=["status", "updated_at"])
    if status not in OPEN_STATUSES:
        cancel_queued(appointment=locked)
    locked.created_follow_up = (
        create_missed_follow_up(appointment=locked, created_by=changed_by)
        if status == Status.MISSED
        else None
    )
    return locked


@transaction.atomic
def reschedule_appointment(
    appointment: Appointment,
    *,
    scheduled_at: datetime,
    assigned_staff: User | None | _Unset = UNSET,
    created_by: User | None = None,
) -> tuple[Appointment, Appointment]:
    """Create a new appointment, mark the old one RESCHEDULED.

    Returns (old, new). Staff carries over unless given. Carried or given
    staff must still be valid.
    """
    old = _lock(appointment)
    if old.status not in RESCHEDULABLE_STATUSES:
        raise ValidationError(
            "Only scheduled, confirmed or missed appointments can be rescheduled."
        )

    staff = old.assigned_staff if isinstance(assigned_staff, _Unset) else assigned_staff
    errors: dict[str, str] = {}
    if not old.patient.is_active:
        errors["patient"] = "Patient is inactive."
    errors |= _type_errors(old.appointment_type, old.health_center_id)
    errors |= _staff_errors(staff, old.health_center_id)
    errors |= _future_errors(scheduled_at)
    if errors:
        raise ValidationError(errors)

    new = Appointment(
        patient_id=old.patient_id,
        health_center_id=old.health_center_id,
        appointment_type_id=old.appointment_type_id,
        scheduled_at=scheduled_at,
        status=Status.SCHEDULED,
        rescheduled_from=old,
        assigned_staff=staff,
        notes=old.notes,
        created_by=created_by,
    )
    new.full_clean(validate_unique=False, validate_constraints=False)
    new.save()

    old.status = Status.RESCHEDULED
    old.save(update_fields=["status", "updated_at"])
    cancel_queued(appointment=old)
    queue_booking_notice(new)
    return old, new
