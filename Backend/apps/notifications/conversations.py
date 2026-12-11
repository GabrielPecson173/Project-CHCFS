"""Conversation routing and idempotent legacy inbox backfill."""

import logging
from collections import defaultdict
from datetime import datetime

from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.health_centers.models import HealthCenter
from apps.audit.models import AuditLog
from apps.notifications.models import (
    Conversation,
    InboundMessage,
    Notification,
    SmsLine,
)
from apps.notifications.providers.base import InvalidRecipient
from apps.notifications.providers.phone import normalize_ph_mobile
from apps.patients.models import Patient

logger = logging.getLogger(__name__)


def normalize_contact_phone(value: str) -> str:
    value = value.strip()
    try:
        return normalize_ph_mobile(value)
    except InvalidRecipient:
        return value[:30]


def resolve_line(
    line_key: str = "", *, provider: str = "smsgate"
) -> tuple[SmsLine | None, bool]:
    """Resolve explicit active key, or the only active provider line as safe fallback."""
    active = SmsLine.objects.filter(is_active=True, provider=provider)
    if line_key:
        line = active.filter(key=line_key).first()
        if line is not None:
            return line, False
    lines = list(active.order_by("id")[:2])
    if len(lines) == 1:
        return lines[0], True
    return None, False


def decide_route(
    *,
    line: SmsLine,
    phone: str,
    matched_patients: list[Patient],
) -> tuple[HealthCenter | None, Patient | None]:
    """Choose center and patient without guessing across centers."""
    if line.health_center_id is not None:
        patients = [
            patient
            for patient in matched_patients
            if patient.health_center_id == line.health_center_id
        ]
        return line.health_center, patients[0] if len(patients) == 1 else None

    centers = {patient.health_center_id for patient in matched_patients}
    if len(centers) != 1:
        return None, None
    patient = matched_patients[0] if len(matched_patients) == 1 else None
    return matched_patients[0].health_center, patient


def touch_conversation(
    conversation: Conversation,
    *,
    direction: str,
    body: str,
    at: datetime | None = None,
) -> Conversation:
    stamp = at or timezone.now()
    if conversation.last_message_at is None or stamp >= conversation.last_message_at:
        conversation.last_message_at = stamp
        conversation.last_preview = body
        conversation.last_direction = direction
        conversation.save(
            update_fields=[
                "last_message_at",
                "last_preview",
                "last_direction",
                "updated_at",
            ]
        )
    return conversation


def get_or_create_sms_conversation(
    *,
    line: SmsLine,
    phone: str,
    health_center,
    patient: Patient | None,
    body: str = "",
    at: datetime | None = None,
) -> tuple[Conversation, bool]:
    """Create one thread per line and phone; existing thread remains authoritative."""
    normalized = normalize_contact_phone(phone)
    with transaction.atomic():
        conversation, created = Conversation.objects.get_or_create(
            line=line,
            channel=Conversation.Channel.SMS,
            contact_phone=normalized,
            defaults={
                "health_center": health_center,
                "patient": patient,
            },
        )
    if body:
        touch_conversation(
            conversation,
            direction=Conversation.Direction.INBOUND,
            body=body,
            at=at,
        )
    return conversation, created


def _audit_actor_for_reply(notification: Notification) -> tuple[User | None, datetime]:
    log = (
        AuditLog.objects.filter(
            action=AuditLog.Action.CREATE,
            target_type=notification._meta.label,
            target_id=str(notification.pk),
        )
        .select_related("actor")
        .order_by("-created_at", "-id")
        .first()
    )
    return (log.actor, log.created_at) if log else (None, notification.created_at)


def _outbound_owner(notification: Notification) -> tuple[User | None, datetime]:
    if notification.kind == "reply":
        return _audit_actor_for_reply(notification)
    return notification.sent_by, notification.sent_at or notification.created_at


def _valid_backfill_owner(
    user: User | None, *, health_center_id: int | None, patient: Patient | None
) -> bool:
    if (
        user is None
        or not user.is_active
        or health_center_id is None
        or user.health_center_id != health_center_id
        or user.role
        not in {
            User.Role.HEALTH_CENTER_ADMIN,
            User.Role.NURSE_MIDWIFE,
            User.Role.BHW,
        }
    ):
        return False
    if user.role == User.Role.BHW:
        return patient is not None and patient.assigned_bhw_id == user.pk
    return True


@transaction.atomic
def backfill_conversations() -> dict[str, int]:
    """Idempotently thread legacy inbound SMS and related staff SMS notifications."""
    default_line, _ = SmsLine.objects.get_or_create(
        key="smsgate-default",
        defaults={
            "provider": "smsgate",
            "number": "",
            "health_center": None,
            "is_active": True,
        },
    )

    inbound_groups: dict[str, list[InboundMessage]] = defaultdict(list)
    for row in InboundMessage.objects.select_related("health_center", "patient").order_by(
        "received_at", "id"
    ):
        normalized = normalize_contact_phone(row.phone)
        if normalized:
            inbound_groups[normalized].append(row)

    outbound_rows = list(
        Notification.objects.filter(
            channel=Notification.Channel.SMS,
            kind__in=("manual", "reply"),
        )
        .select_related("health_center", "patient", "sent_by")
        .order_by("created_at", "id")
    )
    outbound_groups: dict[str, list[Notification]] = defaultdict(list)
    for row in outbound_rows:
        normalized = normalize_contact_phone(row.recipient)
        if normalized:
            outbound_groups[normalized].append(row)

    stats = {"conversations": 0, "inbound_messages": 0, "notifications": 0}
    for phone, rows in inbound_groups.items():
        center_ids = {row.health_center_id for row in rows}
        health_center_id = (
            next(iter(center_ids)) if len(center_ids) == 1 else None
        )

        patient_ids = {row.patient_id for row in rows}
        patient = None
        if (
            health_center_id is not None
            and len(patient_ids) == 1
            and None not in patient_ids
        ):
            from apps.notifications.inbox import match_patients

            candidates = [
                candidate
                for candidate in match_patients(phone)
                if candidate.health_center_id == health_center_id
            ]
            if len(candidates) == 1 and candidates[0].pk == next(iter(patient_ids)):
                patient = candidates[0]

        linked_ids = {row.conversation_id for row in rows if row.conversation_id}
        if len(linked_ids) == 1:
            conversation = Conversation.objects.get(pk=next(iter(linked_ids)))
            created = False
        else:
            conversation, created = Conversation.objects.get_or_create(
                line=default_line,
                channel=Conversation.Channel.SMS,
                contact_phone=phone,
                defaults={
                    "health_center_id": health_center_id,
                    "patient": patient,
                },
            )
        if created:
            stats["conversations"] += 1

        for row in rows:
            if row.conversation_id != conversation.pk:
                row.conversation = conversation
                row.save(update_fields=["conversation"])
                stats["inbound_messages"] += 1

        notifications = outbound_groups.get(phone, [])
        outbound_owners = []
        for row in notifications:
            if row.conversation_id != conversation.pk:
                row.conversation = conversation
                row.save(update_fields=["conversation", "updated_at"])
                stats["notifications"] += 1
            actor, stamp = _outbound_owner(row)
            outbound_owners.append((stamp, actor))

        timeline: list[tuple[datetime, str, str]] = [
            (row.received_at, Conversation.Direction.INBOUND, row.body) for row in rows
        ]
        timeline.extend(
            (
                row.sent_at or row.created_at,
                Conversation.Direction.OUTBOUND,
                row.body,
            )
            for row in notifications
        )
        if timeline:
            stamp, direction, preview = max(timeline, key=lambda item: item[0])
            touch_conversation(
                conversation, direction=direction, body=preview, at=stamp
            )

        if outbound_owners:
            first_actor = min(outbound_owners, key=lambda item: item[0])[1]
            latest_actor = max(outbound_owners, key=lambda item: item[0])[1]
            center_id = conversation.health_center_id
            linked_patient = conversation.patient
            changed_fields = []
            if conversation.created_by_id is None and _valid_backfill_owner(
                first_actor,
                health_center_id=center_id,
                patient=linked_patient,
            ):
                conversation.created_by = first_actor
                changed_fields.append("created_by")
            if conversation.assigned_to_id is None and _valid_backfill_owner(
                latest_actor,
                health_center_id=center_id,
                patient=linked_patient,
            ):
                conversation.assigned_to = latest_actor
                changed_fields.append("assigned_to")
            if changed_fields:
                conversation.save(update_fields=[*changed_fields, "updated_at"])

    return stats
