"""Inbound provider webhooks: parse, dedupe, apply.

One webhook call becomes one `InboundEvent`. A repeated event is ignored.
Event and apply run in one transaction, so a crash lets the provider retry.
"""

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from datetime import timezone as dt_timezone
from typing import Any

from django.db import transaction
from django.utils.dateparse import parse_datetime

from apps.notifications.inbox import receive_sms
from apps.notifications.models import InboundEvent
from apps.notifications.queue import apply_delivery_report

SMSGATE = "smsgate"
BREVO = "brevo"

SMS_RECEIVED = "sms:received"
ERROR_MAX_LENGTH = 255
BREVO_TAG_PREFIX = "ref-"
# Brevo names differ between subscription and payload. Compare without case or separators.
BREVO_DELIVERED = frozenset({"delivered"})
BREVO_FAILED = frozenset({"hardbounce", "blocked", "invalid", "invalidemail", "error"})

Outcome = InboundEvent.Outcome


@dataclass(frozen=True, slots=True)
class ParsedEvent:
    event_id: str
    event_type: str
    # Ids that may match one of our messages, best first.
    message_ids: tuple[str, ...] = ()
    # None when the event is not a delivery report.
    delivered: bool | None = None
    error: str = ""
    at: datetime | None = None


def _hash(*parts: object) -> str:
    return hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest()


def _text(value: object) -> str:
    return value.strip() if isinstance(value, str) else ""


def _aware(value: object) -> datetime | None:
    parsed = parse_datetime(value) if isinstance(value, str) else None
    return parsed if parsed is not None and parsed.tzinfo is not None else None


def parse_smsgate(data: dict[str, Any]) -> ParsedEvent | None:
    event_type = _text(data.get("event"))[:40]
    payload = data.get("payload")
    if not event_type or not isinstance(payload, dict):
        return None
    event_id = _text(data.get("id"))[:100] or _hash(
        json.dumps(data, sort_keys=True, default=str)
    )
    message_id = _text(payload.get("messageId"))
    message_ids = (message_id,) if message_id else ()

    match event_type:
        case "sms:delivered":
            return ParsedEvent(
                event_id,
                event_type,
                message_ids,
                delivered=True,
                at=_aware(payload.get("deliveredAt")),
            )
        case "sms:failed":
            return ParsedEvent(
                event_id,
                event_type,
                message_ids,
                delivered=False,
                error=_text(payload.get("reason")) or "SMS delivery failed.",
                at=_aware(payload.get("failedAt")),
            )
        case "sms:received":
            return ParsedEvent(
                event_id, event_type, at=_aware(payload.get("receivedAt"))
            )
        case _:
            return ParsedEvent(event_id, event_type)


def parse_brevo(data: dict[str, Any]) -> ParsedEvent | None:
    event_type = _text(data.get("event"))[:40]
    if not event_type:
        return None
    kind = event_type.replace("_", "").replace("-", "").lower()
    message_id = _text(data.get("message-id"))
    tags = data.get("tags")
    refs = tuple(
        tag.removeprefix(BREVO_TAG_PREFIX)
        for tag in (tags if isinstance(tags, list) else [])
        if isinstance(tag, str) and tag.startswith(BREVO_TAG_PREFIX)
    )
    message_ids = (*((message_id,) if message_id else ()), *refs)
    stamp = data.get("ts_epoch") or data.get("ts_event") or data.get("ts") or ""
    # Brevo's `id` is the webhook id, not an event id. Build our own.
    event_id = _hash(message_id or refs, kind, stamp)

    at = None
    ts_event = data.get("ts_event")
    if isinstance(ts_event, int) and not isinstance(ts_event, bool):
        try:
            at = datetime.fromtimestamp(ts_event, tz=dt_timezone.utc)
        except (OverflowError, OSError, ValueError):
            at = None

    if kind in BREVO_DELIVERED:
        return ParsedEvent(event_id, event_type, message_ids, delivered=True, at=at)
    if kind in BREVO_FAILED:
        reason = _text(data.get("reason"))
        error = f"Email {event_type}: {reason}" if reason else f"Email {event_type}."
        return ParsedEvent(
            event_id,
            event_type,
            message_ids,
            delivered=False,
            error=error[:ERROR_MAX_LENGTH],
            at=at,
        )
    return ParsedEvent(event_id, event_type)


@transaction.atomic
def record_event(
    *,
    provider: str,
    parsed: ParsedEvent,
    data: dict[str, Any],
    line_key: str = "",
) -> tuple[InboundEvent, bool]:
    """Store once and apply. Returns the event and whether it is new."""
    is_message = parsed.event_type == SMS_RECEIVED
    event, created = InboundEvent.objects.get_or_create(
        provider=provider,
        event_id=parsed.event_id,
        defaults={
            "event_type": parsed.event_type,
            "payload": data if is_message else {},
        },
    )
    if not created:
        return event, False

    if is_message:
        event._line_key = line_key
        message = receive_sms(event=event, data=data, received_at=parsed.at)
        event.outcome = (
            Outcome.STORED
            if message.conversation_id is not None
            else Outcome.UNMATCHED
        )
    elif parsed.delivered is not None:
        for message_id in parsed.message_ids:
            row = apply_delivery_report(
                provider_message_id=message_id,
                delivered=parsed.delivered,
                at=parsed.at,
                error=parsed.error,
            )
            if row is not None:
                event.notification = row
                break
        event.outcome = (
            Outcome.MATCHED if event.notification is not None else Outcome.UNMATCHED
        )
    event.save(update_fields=["outcome", "notification"])
    return event, True
