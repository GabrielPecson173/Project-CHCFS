"""Inbound texts: match to patients, honor opt-out, mark read, staff reply."""

import logging
import re
from datetime import datetime
from typing import Any, Final

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F, Value
from django.db.models.functions import Replace
from django.utils import timezone

from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.notifications.conversations import (
    decide_route,
    get_or_create_sms_conversation,
    resolve_line,
    touch_conversation,
)
from apps.notifications.models import (
    Conversation,
    InboundEvent,
    InboundMessage,
    MessageTemplate,
    Notification,
)
from apps.notifications.providers.base import InvalidRecipient
from apps.notifications.providers.phone import normalize_ph_mobile
from apps.notifications.queue import enqueue
from apps.patients.models import Patient, PatientPreference

REPLY_MAX_LENGTH: Final = 320
BODY_MAX_LENGTH: Final = 1600
PHONE_MAX_LENGTH: Final = 30
OPT_OUT_ACTOR: Final = "system:sms-opt-out"
# Whole message must be one of these, ignoring case and punctuation.
OPT_OUT_WORDS: Final = frozenset(
    {"stop", "stopall", "unsubscribe", "cancel", "end", "quit", "huwag", "huwagna"}
)
_PHONE_SEPARATORS: Final = " -().+"
logger = logging.getLogger(__name__)


def is_opt_out(body: str) -> bool:
    return re.sub(r"\W", "", body.lower()) in OPT_OUT_WORDS


def _digits_only(field: str):
    expression = F(field)
    for char in _PHONE_SEPARATORS:
        expression = Replace(expression, Value(char), Value(""))
    return expression


def match_patients(phone: str) -> list[Patient]:
    """Active patients whose contact number ends with the sender's 10 digits."""
    return list(
        Patient.objects.select_related("health_center")
        .annotate(contact_digits=_digits_only("contact_number"))
        .filter(is_active=True, contact_digits__endswith=phone[-10:])
    )


def _text(value: object) -> str:
    return value.strip() if isinstance(value, str) else ""


def apply_opt_out(patients: list[Patient]) -> None:
    """Sender asked to stop. Decline consent and drop unsent texts."""
    now = timezone.now()
    for patient in patients:
        preference, _ = PatientPreference.objects.select_for_update().get_or_create(
            patient=patient
        )
        if preference.consent_status == PatientPreference.Consent.DECLINED:
            continue
        preference.consent_status = PatientPreference.Consent.DECLINED
        preference.consent_recorded_at = now
        preference.consent_recorded_by = None
        preference.save(
            update_fields=[
                "consent_status",
                "consent_recorded_at",
                "consent_recorded_by",
                "updated_at",
            ]
        )
        AuditLog.objects.create(
            actor=None,
            actor_username=OPT_OUT_ACTOR,
            health_center=patient.health_center,
            action=AuditLog.Action.UPDATE,
            target_type=preference._meta.label,
            target_id=str(preference.pk),
            changed_fields=["consent_status"],
        )
    Notification.objects.filter(
        patient__in=patients,
        channel=Notification.Channel.SMS,
        status=Notification.Status.QUEUED,
    ).update(status=Notification.Status.CANCELLED, updated_at=now)


def receive_sms(
    *, event: InboundEvent, data: dict[str, Any], received_at: datetime | None
) -> InboundMessage:
    """Create the inbox row for one `sms:received` event."""
    payload = data.get("payload")
    payload = payload if isinstance(payload, dict) else {}
    body = _text(payload.get("message"))[:BODY_MAX_LENGTH]
    raw_phone = _text(payload.get("sender") or payload.get("phoneNumber"))
    try:
        phone = normalize_ph_mobile(raw_phone)
    except InvalidRecipient:
        phone = ""

    patients = match_patients(phone) if phone else []
    centers = {patient.health_center_id for patient in patients}
    opt_out = is_opt_out(body)

    conversation = None
    line_key = getattr(event, "_line_key", "")
    if phone:
        line, used_fallback = resolve_line(line_key, provider=event.provider)
        if line is not None:
            health_center, patient = decide_route(
                line=line,
                phone=phone,
                matched_patients=patients,
            )
            conversation, _ = get_or_create_sms_conversation(
                line=line,
                phone=phone,
                health_center=health_center,
                patient=patient,
            )
            # Existing conversation is authoritative; never relink its contact.
            health_center = conversation.health_center
            patient = conversation.patient
            if used_fallback:
                logger.warning(
                    "SMSGate inbound event resolved through single active SMS line",
                    extra={"event_id": event.event_id, "line_key": line.key},
                )
        else:
            health_center = patients[0].health_center if len(centers) == 1 else None
            patient = patients[0] if len(patients) == 1 else None
            logger.warning(
                "SMSGate inbound event has no unambiguous active SMS line",
                extra={"event_id": event.event_id, "line_key": line_key},
            )
    else:
        health_center = patients[0].health_center if len(centers) == 1 else None
        patient = patients[0] if len(patients) == 1 else None

    message = InboundMessage.objects.create(
        event=event,
        health_center=health_center,
        patient=patient,
        phone=(phone or raw_phone)[:PHONE_MAX_LENGTH],
        conversation=conversation,
        body=body,
        received_at=received_at or timezone.now(),
        is_opt_out=opt_out,
    )
    if conversation is not None:
        touch_conversation(
            conversation,
            direction=Conversation.Direction.INBOUND,
            body=body,
            at=message.received_at,
        )
    if opt_out and patients:
        apply_opt_out(patients)
    return message


def mark_read(message: InboundMessage, *, user: User) -> InboundMessage:
    if message.read_at is None:
        message.read_at = timezone.now()
        message.read_by = user
        message.save(update_fields=["read_at", "read_by"])
    return message


@transaction.atomic
def reply_to_message(
    message: InboundMessage, *, body: str, user: User
) -> Notification:
    """Queue an SMS answer. Goes through the normal queue and delivery tracking."""
    body = body.strip()
    if not body:
        raise ValidationError("Message is empty.")
    if len(body) > REPLY_MAX_LENGTH:
        raise ValidationError(f"Message is over {REPLY_MAX_LENGTH} characters.")

    patient = message.patient
    if patient is None:
        raise ValidationError("Sender is not linked to one patient.")
    if not (patient.is_active and patient.health_center.is_active):
        raise ValidationError("Patient or health center is inactive.")
    if PatientPreference.objects.filter(
        patient=patient, consent_status=PatientPreference.Consent.DECLINED
    ).exists():
        raise ValidationError("Patient declined messages.")
    try:
        phone = normalize_ph_mobile(message.phone)
    except InvalidRecipient as error:
        raise ValidationError("Sender number cannot receive SMS.") from error

    row, _ = enqueue(
        health_center=patient.health_center,
        patient=patient,
        kind=MessageTemplate.Kind.REPLY,
        channel=Notification.Channel.SMS,
        recipient=phone,
        recipient_name=patient.full_name,
        body=body,
    )
    row.in_reply_to = message
    row.save(update_fields=["in_reply_to", "updated_at"])
    mark_read(message, user=user)
    return row
