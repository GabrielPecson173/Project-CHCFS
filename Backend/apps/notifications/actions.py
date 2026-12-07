"""Manual retry and cancel of queued messages."""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.notifications.eligibility import KEY_PREFIX, is_outdated
from apps.notifications.models import Notification, new_reference

Status = Notification.Status


def _locked(notification: Notification) -> Notification:
    return Notification.objects.select_for_update().get(pk=notification.pk)


@transaction.atomic
def retry_notification(notification: Notification) -> Notification:
    row = _locked(notification)
    if row.status != Status.FAILED:
        raise ValidationError("Only a failed message can be retried.")
    now = timezone.now()
    # A row without a key belongs to an old appointment time.
    if not (row.dedupe_key or "").startswith(KEY_PREFIX) or is_outdated(row, now=now):
        raise ValidationError(
            "This message is outdated. The appointment or patient consent changed."
        )
    row.status = Status.QUEUED
    row.attempts = 0
    row.next_attempt_at = now
    row.failed_at = None
    row.last_error = ""
    row.provider_message_id = ""
    # Providers may reject a repeated id.
    row.reference = new_reference()
    row.save()
    return row


@transaction.atomic
def cancel_notification(notification: Notification) -> Notification:
    row = _locked(notification)
    if row.status != Status.QUEUED:
        raise ValidationError("Only a queued message can be cancelled.")
    row.status = Status.CANCELLED
    row.save(update_fields=["status", "updated_at"])
    return row
