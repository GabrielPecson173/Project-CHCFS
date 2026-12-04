from datetime import datetime
from typing import Final

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.appointments.models import Appointment
from apps.follow_ups.models import ContactAttempt, Escalation, FollowUp
from apps.follow_ups.selectors import OVERDUE_APPOINTMENT_STATUSES

# A follow-up only makes sense while the appointment is unresolved.
ELIGIBLE_APPOINTMENT_STATUSES: Final = frozenset(OVERDUE_APPOINTMENT_STATUSES)

# Roles and same-center rules for staff, assignee, closer and escalation actors
# are enforced by the models. Services do not repeat them.


def _lock(follow_up: FollowUp) -> FollowUp:
    return FollowUp.objects.select_for_update().get(pk=follow_up.pk)


# --- Follow-ups ----------------------------------------------------------


@transaction.atomic
def create_follow_up(
    *,
    appointment: Appointment,
    assigned_to: User | None = None,
    created_by: User | None = None,
) -> FollowUp:
    """One per appointment."""
    locked = Appointment.objects.select_for_update().get(pk=appointment.pk)
    if locked.status not in ELIGIBLE_APPOINTMENT_STATUSES:
        raise ValidationError(
            {
                "appointment": (
                    "Follow-up needs a scheduled, confirmed or missed appointment."
                )
            }
        )
    if FollowUp.objects.filter(appointment=locked).exists():
        raise ValidationError(
            {"appointment": "A follow-up already exists for this appointment."}
        )
    follow_up = FollowUp(
        appointment=locked,
        health_center_id=locked.health_center_id,
        assigned_to=assigned_to,
        created_by=created_by,
    )
    follow_up.save()
    return follow_up


@transaction.atomic
def create_missed_follow_up(
    *, appointment: Appointment, created_by: User | None = None
) -> FollowUp | None:
    """Automatic creation for a missed appointment. None if one already exists.

    Assigns the appointment's staff when that is an active nurse/midwife of the
    same health center. Otherwise leaves it unassigned.
    """
    locked = Appointment.objects.select_for_update().get(pk=appointment.pk)
    if FollowUp.objects.filter(appointment=locked).exists():
        return None
    staff = locked.assigned_staff
    eligible = (
        staff is not None
        and staff.is_active
        and staff.role == User.Role.NURSE_MIDWIFE
        and staff.health_center_id == locked.health_center_id
    )
    return create_follow_up(
        appointment=locked,
        assigned_to=staff if eligible else None,
        created_by=created_by,
    )


@transaction.atomic
def assign_follow_up(follow_up: FollowUp, *, assigned_to: User | None) -> FollowUp:
    """Set or clear the assignee. Model checks role and center."""
    locked = _lock(follow_up)
    if locked.closed_at is not None:
        raise ValidationError("Follow-up is closed.")
    new_id = assigned_to.pk if assigned_to else None
    if new_id == locked.assigned_to_id:
        return locked
    locked.assigned_to = assigned_to
    locked.save(update_fields=["assigned_to", "updated_at"])
    return locked


@transaction.atomic
def close_follow_up(
    follow_up: FollowUp, *, closed_by: User, reason: str
) -> FollowUp:
    """Manual close. Never closes automatically. Escalations are left as they are."""
    locked = _lock(follow_up)
    if locked.closed_at is not None:
        raise ValidationError("Follow-up is already closed.")
    if reason not in FollowUp.ClosureReason.values:
        raise ValidationError({"closure_reason": "Invalid closure reason."})
    locked.closed_at = timezone.now()
    locked.closed_by = closed_by
    locked.closure_reason = reason
    locked.save(
        update_fields=["closed_at", "closed_by", "closure_reason", "updated_at"]
    )
    return locked


# --- Contact attempts ----------------------------------------------------


@transaction.atomic
def record_contact_attempt(
    follow_up: FollowUp,
    *,
    staff: User,
    channel: str,
    outcome: str,
    attempted_at: datetime | None = None,
    notes: str = "",
) -> ContactAttempt:
    """Append one attempt. Model numbers it and enforces the limit of 3."""
    locked = _lock(follow_up)
    if locked.closed_at is not None:
        raise ValidationError({"follow_up": "Follow-up is closed."})
    if locked.contact_attempts.filter(outcome=ContactAttempt.Outcome.REACHED).exists():
        raise ValidationError(
            {"follow_up": "Patient already reached. Close the follow-up."}
        )

    attempt = ContactAttempt(
        follow_up=locked,
        staff=staff,
        channel=channel,
        outcome=outcome,
        notes=notes.strip(),
    )
    if attempted_at is not None:
        attempt.attempted_at = attempted_at
    attempt.full_clean(
        exclude=["attempt_number"], validate_unique=False, validate_constraints=False
    )
    attempt.save()
    return attempt


# --- Escalations ---------------------------------------------------------


@transaction.atomic
def escalate_follow_up(
    follow_up: FollowUp, *, flagged_by: User, reason: str
) -> Escalation:
    """Manual flag. Model requires 3 unsuccessful attempts and a valid actor."""
    locked = _lock(follow_up)
    reason = reason.strip()
    if not reason:
        raise ValidationError({"reason": "Reason is required."})
    if locked.escalations.filter(resolved_at__isnull=True).exists():
        raise ValidationError("Follow-up is already escalated.")
    return Escalation.objects.create(
        follow_up=locked, flagged_by=flagged_by, reason=reason
    )


@transaction.atomic
def resolve_escalation(
    escalation: Escalation, *, resolved_by: User, resolution_notes: str = ""
) -> Escalation:
    locked = Escalation.objects.select_for_update().get(pk=escalation.pk)
    if locked.resolved_at is not None:
        raise ValidationError("Escalation is already resolved.")
    locked.resolved_at = timezone.now()
    locked.resolved_by = resolved_by
    locked.resolution_notes = resolution_notes.strip()
    locked.save(update_fields=["resolved_at", "resolved_by", "resolution_notes"])
    return locked
