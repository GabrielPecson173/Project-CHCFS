"""Conversation routing and patient linking. Callers record the audit row when `changed` is true."""

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from apps.accounts.models import User
from apps.health_centers.models import HealthCenter
from apps.notifications.inbox import apply_opt_out
from apps.notifications.models import Conversation
from apps.notifications.ownership import _lock_visible
from apps.patients.models import Patient

# BHW cannot own a conversation without a linked patient, so BHW never links.
LINK_ROLES = frozenset({User.Role.HEALTH_CENTER_ADMIN, User.Role.NURSE_MIDWIFE})


@transaction.atomic
def route_conversation(
    conversation: Conversation, *, health_center: HealthCenter, actor: User
) -> tuple[Conversation, bool]:
    """Send an unrouted conversation to a health center. System admin only."""
    if actor.role != User.Role.SYSTEM_ADMIN:
        raise PermissionDenied("Only a system admin can route.")
    locked = _lock_visible(conversation, actor)
    if not health_center.is_active:
        raise ValidationError("Health center is inactive.")
    line_center_id = locked.line.health_center_id
    if line_center_id is not None and line_center_id != health_center.pk:
        raise ValidationError("SMS line belongs to another health center.")
    locked.health_center = health_center
    locked.save(update_fields=["health_center", "updated_at"])
    locked.inbound_messages.update(health_center=health_center)
    return locked, True


@transaction.atomic
def link_patient(
    conversation: Conversation, *, patient: Patient, actor: User
) -> tuple[Conversation, bool]:
    """Link one patient to an unlinked conversation. Admin or nurse owner. Never replaces."""
    if actor.role not in LINK_ROLES:
        raise PermissionDenied("Your role cannot link patients.")
    locked = _lock_visible(conversation, actor)
    patient = Patient.objects.select_related("health_center").get(pk=patient.pk)
    if locked.patient_id == patient.pk:
        return locked, False
    if locked.patient_id is not None:
        raise ValidationError("Conversation has a patient. Unlink it first.")
    if patient.health_center_id != locked.health_center_id:
        raise ValidationError("Patient belongs to another health center.")
    if not patient.is_active:
        raise ValidationError("Patient is inactive.")
    owner = locked.assigned_to
    if (
        owner is not None
        and owner.role == User.Role.BHW
        and patient.assigned_bhw_id != owner.pk
    ):
        raise ValidationError("Owner BHW is not assigned to this patient. Transfer first.")
    locked.patient = patient
    locked.save(update_fields=["patient", "updated_at"])
    locked.inbound_messages.update(patient=patient)
    # A stop request that arrived before the link must still be honored.
    if locked.inbound_messages.filter(is_opt_out=True).exists():
        apply_opt_out([patient])
    return locked, True


@transaction.atomic
def unlink_patient(
    conversation: Conversation, *, actor: User
) -> tuple[Conversation, bool]:
    """Remove a wrong patient link. Health center admin or nurse owner."""
    if actor.role not in LINK_ROLES:
        raise PermissionDenied("Your role cannot unlink patients.")
    locked = _lock_visible(conversation, actor)
    if locked.patient_id is None:
        return locked, False
    locked.patient = None
    locked.save(update_fields=["patient", "updated_at"])
    locked.inbound_messages.update(patient=None)
    return locked, True
