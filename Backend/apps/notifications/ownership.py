"""Conversation ownership and transfers. Callers record the audit row when `changed` is true."""

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from apps.accounts.models import User
from apps.notifications.models import (
    Conversation,
    ConversationReview,
    ConversationTransfer,
)
from apps.notifications.selectors import (
    stranded_conversations,
    visible_conversations,
)

OWNER_ROLES = frozenset(
    {User.Role.HEALTH_CENTER_ADMIN, User.Role.NURSE_MIDWIFE, User.Role.BHW}
)
REASON_MAX_LENGTH = ConversationTransfer._meta.get_field("reason").max_length
REVIEW_REASON_MAX_LENGTH = ConversationReview._meta.get_field("reason").max_length


def validate_owner(conversation: Conversation, user: User) -> None:
    """Raise when this user may not own this conversation."""
    if conversation.health_center_id is None:
        raise ValidationError("Conversation has no health center.")
    if not conversation.health_center.is_active:
        raise ValidationError("Health center is inactive.")
    if not user.is_active:
        raise ValidationError("Staff account is inactive.")
    if user.role not in OWNER_ROLES:
        raise ValidationError("Role cannot own conversations.")
    if user.health_center_id != conversation.health_center_id:
        raise ValidationError("Staff belongs to another health center.")
    if user.role == User.Role.BHW and (
        conversation.patient is None
        or conversation.patient.assigned_bhw_id != user.pk
    ):
        raise ValidationError("BHW is not assigned to this patient.")


def _lock_visible(conversation: Conversation, actor: User) -> Conversation:
    """Lock the row, then check access against its current state."""
    locked = Conversation.objects.select_for_update().get(pk=conversation.pk)
    if not visible_conversations(actor).filter(pk=locked.pk).exists():
        raise PermissionDenied("You cannot access this conversation.")
    return locked


def _set_owner(conversation: Conversation, owner: User | None) -> None:
    conversation.assigned_to = owner
    conversation.save(update_fields=["assigned_to", "updated_at"])


@transaction.atomic
def assign_conversation(
    conversation: Conversation, *, assignee: User, actor: User
) -> tuple[Conversation, bool]:
    """Give an unowned conversation an owner. Health center admin only."""
    locked = _lock_visible(conversation, actor)
    if actor.role != User.Role.HEALTH_CENTER_ADMIN:
        raise PermissionDenied("Only a health center admin can assign.")
    validate_owner(locked, assignee)
    if locked.assigned_to_id == assignee.pk:
        return locked, False
    if locked.assigned_to_id is not None:
        raise ValidationError("Conversation has an owner. Transfer it instead.")
    _set_owner(locked, assignee)
    return locked, True


@transaction.atomic
def unassign_conversation(
    conversation: Conversation, *, actor: User
) -> tuple[Conversation, bool]:
    """Return to the center queue. Health center admin or current owner."""
    locked = _lock_visible(conversation, actor)
    if (
        actor.role != User.Role.HEALTH_CENTER_ADMIN
        and locked.assigned_to_id != actor.pk
    ):
        raise PermissionDenied("You cannot unassign this conversation.")
    if locked.assigned_to_id is None:
        return locked, False
    _set_owner(locked, None)
    return locked, True


@transaction.atomic
def transfer_conversation(
    conversation: Conversation, *, to_user: User, actor: User, reason: str
) -> ConversationTransfer:
    """Move between owners and keep history. Health center admin or current owner."""
    locked = _lock_visible(conversation, actor)
    if (
        actor.role != User.Role.HEALTH_CENTER_ADMIN
        and locked.assigned_to_id != actor.pk
    ):
        raise PermissionDenied("You cannot transfer this conversation.")
    reason = reason.strip()
    if not reason:
        raise ValidationError("Reason is required.")
    if len(reason) > REASON_MAX_LENGTH:
        raise ValidationError(f"Reason is over {REASON_MAX_LENGTH} characters.")
    from_user = locked.assigned_to
    if from_user is None:
        raise ValidationError("Conversation has no owner. Assign it instead.")
    if from_user.pk == to_user.pk:
        raise ValidationError("Staff already owns this conversation.")
    validate_owner(locked, to_user)
    _set_owner(locked, to_user)
    return ConversationTransfer.objects.create(
        conversation=locked,
        from_user=from_user,
        to_user=to_user,
        transferred_by=actor,
        reason=reason,
    )


@transaction.atomic
def review_conversation(
    conversation: Conversation, *, actor: User, reason: str
) -> ConversationReview:
    """Record an audited review of a conversation. Health center admin, own center."""
    if (
        not actor.is_active
        or actor.role != User.Role.HEALTH_CENTER_ADMIN
        or actor.health_center_id is None
    ):
        raise PermissionDenied("Only a health center admin can review.")
    locked = Conversation.objects.select_for_update().get(pk=conversation.pk)
    if locked.health_center_id != actor.health_center_id:
        raise PermissionDenied("You cannot access this conversation.")
    reason = reason.strip()
    if not reason:
        raise ValidationError("Reason is required.")
    if len(reason) > REVIEW_REASON_MAX_LENGTH:
        raise ValidationError(f"Reason is over {REVIEW_REASON_MAX_LENGTH} characters.")
    return ConversationReview.objects.create(
        reviewer=actor, conversation=locked, reason=reason
    )


@transaction.atomic
def release_stranded_conversation(
    conversation: Conversation, *, actor: User, reason: str
) -> ConversationTransfer:
    """Return a stranded conversation to the center queue. Keeps history."""
    if actor.role != User.Role.HEALTH_CENTER_ADMIN:
        raise PermissionDenied("Only a health center admin can release.")
    locked = Conversation.objects.select_for_update().get(pk=conversation.pk)
    if not stranded_conversations(actor).filter(pk=locked.pk).exists():
        if locked.health_center_id != actor.health_center_id:
            raise PermissionDenied("You cannot access this conversation.")
        raise ValidationError("Conversation is not stranded.")
    reason = reason.strip()
    if not reason:
        raise ValidationError("Reason is required.")
    if len(reason) > REASON_MAX_LENGTH:
        raise ValidationError(f"Reason is over {REASON_MAX_LENGTH} characters.")
    from_user = locked.assigned_to
    _set_owner(locked, None)
    return ConversationTransfer.objects.create(
        conversation=locked,
        from_user=from_user,
        to_user=None,
        transferred_by=actor,
        reason=reason,
    )
