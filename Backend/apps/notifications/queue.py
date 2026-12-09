"""Database-backed queue. Rows in `notifications` are the jobs.

Flow: queued -> sending -> sent -> delivered. A retryable error puts the row
back to queued with a later time. Other errors end in failed. Delivery reports
move sent -> delivered or failed.
"""

import logging
from collections import Counter
from datetime import datetime, timedelta

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.appointments.models import Appointment
from apps.health_centers.models import HealthCenter
from apps.notifications.eligibility import is_outdated
from apps.notifications.models import MessageTemplate, Notification
from apps.notifications.providers import ProviderError, send_email, send_sms
from apps.notifications.selectors import get_settings
from apps.patients.models import Patient

logger = logging.getLogger(__name__)

Status = Notification.Status

MAX_ATTEMPTS = 5
# Wait before attempt 2, 3, 4, 5. The last value repeats if MAX_ATTEMPTS grows.
RETRY_DELAYS = (
    timedelta(minutes=1),
    timedelta(minutes=5),
    timedelta(minutes=15),
    timedelta(hours=1),
)
# A send this old means the worker died. Never auto-resend: the provider may
# already have accepted it.
STALE_AFTER = timedelta(minutes=10)
STALE_ERROR = "Worker stopped during send. Check the provider before resending."
ERROR_MAX_LENGTH = 255


def enqueue(
    *,
    health_center: HealthCenter,
    patient: Patient,
    appointment: Appointment | None = None,
    kind: str,
    channel: str,
    recipient: str,
    recipient_name: str = "",
    subject: str = "",
    body: str,
    send_at: datetime | None = None,
    dedupe_key: str | None = None,
) -> tuple[Notification, bool]:
    """Add a queued message. Returns the row and whether it is new.

    A repeated `dedupe_key` returns the existing row unchanged.
    """
    if dedupe_key:
        existing = Notification.objects.filter(dedupe_key=dedupe_key).first()
        if existing is not None:
            return existing, False

    try:
        with transaction.atomic():
            row = Notification.objects.create(
                health_center=health_center,
                patient=patient,
                appointment=appointment,
                kind=kind,
                channel=channel,
                recipient=recipient,
                recipient_name=recipient_name,
                subject=subject if channel == Notification.Channel.EMAIL else "",
                body=body,
                next_attempt_at=send_at or timezone.now(),
                dedupe_key=dedupe_key or None,
            )
    except IntegrityError:
        # Lost a race on dedupe_key.
        if not dedupe_key:
            raise
        return Notification.objects.get(dedupe_key=dedupe_key), False
    return row, True


def cancel_queued(*, appointment: Appointment) -> int:
    """Cancel messages for an appointment that have not started sending."""
    return Notification.objects.filter(
        appointment=appointment, status=Status.QUEUED
    ).update(status=Status.CANCELLED, updated_at=timezone.now())


def recover_stale(*, now: datetime | None = None) -> int:
    now = now or timezone.now()
    return Notification.objects.filter(
        status=Status.SENDING, locked_at__lt=now - STALE_AFTER
    ).update(
        status=Status.FAILED,
        failed_at=now,
        locked_at=None,
        last_error=STALE_ERROR,
        updated_at=now,
    )


def claim_due(*, limit: int, now: datetime | None = None) -> list[Notification]:
    """Lock due rows for this worker. Safe with several workers."""
    now = now or timezone.now()
    with transaction.atomic():
        rows = list(
            Notification.objects.select_for_update(skip_locked=True, of=("self",))
            .select_related("health_center")
            .filter(status=Status.QUEUED, next_attempt_at__lte=now)
            .order_by("next_attempt_at", "id")[:limit]
        )
        Notification.objects.filter(pk__in=[row.pk for row in rows]).update(
            status=Status.SENDING, locked_at=now, updated_at=now
        )
    for row in rows:
        row.status = Status.SENDING
        row.locked_at = now
    return rows


def _window_reopens_at(row: Notification, now: datetime) -> datetime | None:
    """None when sending is allowed now. Else when the send window next opens."""
    # A reply answers a patient who just wrote. Never hold it.
    # An urgent manual message was approved by staff to go out now.
    if row.kind == MessageTemplate.Kind.REPLY or row.urgent_override:
        return None
    window, _ = get_settings(row.health_center)
    local = timezone.localtime(now)
    if window.send_window_start <= local.time() < window.send_window_end:
        return None
    day = local.date()
    if local.time() >= window.send_window_end:
        day += timedelta(days=1)
    return timezone.make_aware(datetime.combine(day, window.send_window_start))


def _send(row: Notification):
    if row.channel == Notification.Channel.SMS:
        return send_sms(to=row.recipient, body=row.body, reference=row.reference)
    return send_email(
        to=row.recipient,
        to_name=row.recipient_name,
        subject=row.subject,
        body=row.body,
        reference=row.reference,
    )


def process(row: Notification, *, now: datetime | None = None) -> Notification:
    """Send one claimed row and record the outcome."""
    now = now or timezone.now()

    if is_outdated(row, now=now):
        row.status = Status.CANCELLED
        row.locked_at = None
        row.save(update_fields=["status", "locked_at", "updated_at"])
        return row

    reopens_at = _window_reopens_at(row, now)
    if reopens_at is not None:
        row.status = Status.QUEUED
        row.locked_at = None
        row.next_attempt_at = reopens_at
        row.save(update_fields=["status", "locked_at", "next_attempt_at", "updated_at"])
        return row

    row.attempts += 1
    row.locked_at = None
    try:
        result = _send(row)
    except ProviderError as error:
        row.last_error = str(error)[:ERROR_MAX_LENGTH]
        if error.retryable and row.attempts < MAX_ATTEMPTS:
            delay = RETRY_DELAYS[min(row.attempts, len(RETRY_DELAYS)) - 1]
            row.status = Status.QUEUED
            row.next_attempt_at = now + delay
        else:
            row.status = Status.FAILED
            row.failed_at = now
    except Exception as error:  # noqa: BLE001 - one bad row must not stop the worker
        logger.exception("Unexpected error sending notification %s", row.pk)
        row.status = Status.FAILED
        row.failed_at = now
        row.last_error = f"Unexpected error: {type(error).__name__}."
    else:
        row.status = Status.SENT
        row.sent_at = now
        row.provider = result.provider
        row.provider_message_id = result.provider_message_id
        row.last_error = ""

    row.save(
        update_fields=[
            "status",
            "attempts",
            "locked_at",
            "next_attempt_at",
            "last_error",
            "provider",
            "provider_message_id",
            "sent_at",
            "failed_at",
            "updated_at",
        ]
    )
    return row


def run_once(*, batch_size: int = 20, now: datetime | None = None) -> Counter[str]:
    """One worker pass. Returns how many rows ended in each status."""
    now = now or timezone.now()
    recover_stale(now=now)
    outcome: Counter[str] = Counter()
    for row in claim_due(limit=batch_size, now=now):
        outcome[process(row, now=now).status] += 1
    return outcome


def apply_delivery_report(
    *,
    provider_message_id: str,
    delivered: bool,
    at: datetime | None = None,
    error: str = "",
) -> Notification | None:
    """Record a provider delivery report. Only a sent message can change.

    Matches the provider id or our own reference. Returns None if not found.
    """
    at = at or timezone.now()
    with transaction.atomic():
        row = (
            Notification.objects.select_for_update()
            .filter(provider_message_id=provider_message_id)
            .first()
            or Notification.objects.select_for_update()
            .filter(reference=provider_message_id)
            .first()
        )
        if row is None or row.status != Status.SENT:
            return row
        if delivered:
            row.status = Status.DELIVERED
            row.delivered_at = at
            row.last_error = ""
        else:
            row.status = Status.FAILED
            row.failed_at = at
            row.last_error = error[:ERROR_MAX_LENGTH]
        row.save(
            update_fields=[
                "status",
                "delivered_at",
                "failed_at",
                "last_error",
                "updated_at",
            ]
        )
        return row
