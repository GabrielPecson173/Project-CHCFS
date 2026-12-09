"""Manual messages. Staff writes one SMS or email to one patient."""

from typing import Final

from django.core.exceptions import PermissionDenied, ValidationError
from django.core.validators import validate_email
from django.db import transaction

from apps.accounts.models import User
from apps.notifications.models import (
    BODY_MAX_LENGTH,
    SUBJECT_MAX_LENGTH,
    MessageTemplate,
    Notification,
)
from apps.notifications.permissions import URGENT_OVERRIDE_ROLES
from apps.notifications.providers.base import InvalidRecipient
from apps.notifications.providers.phone import normalize_ph_mobile
from apps.notifications.queue import enqueue
from apps.patients.models import Patient, PatientPreference

SMS_MAX_LENGTH: Final = 320
OVERRIDE_REASON_MAX_LENGTH: Final = 255


def _recipient(patient: Patient, channel: str) -> str:
    if channel == Notification.Channel.SMS:
        try:
            return normalize_ph_mobile(patient.contact_number)
        except InvalidRecipient as error:
            raise ValidationError(
                {"channel": "Patient has no valid mobile number."}
            ) from error
    email = patient.email.strip()
    try:
        validate_email(email)
    except ValidationError as error:
        raise ValidationError({"channel": "Patient has no valid email."}) from error
    return email


@transaction.atomic
def send_manual_message(
    *,
    patient: Patient,
    channel: str,
    subject: str,
    body: str,
    urgent: bool,
    reason: str,
    user: User,
) -> Notification:
    """Queue one message. Normal send window applies unless `urgent`.

    Urgent needs a senior role and a reason. Both are kept on the row.
    """
    body = body.strip()
    subject = subject.strip()
    reason = reason.strip()

    if not body:
        raise ValidationError({"body": "Message is empty."})
    if channel == Notification.Channel.SMS:
        if len(body) > SMS_MAX_LENGTH:
            raise ValidationError(
                {"body": f"SMS is over {SMS_MAX_LENGTH} characters."}
            )
        subject = ""
    else:
        if not subject:
            raise ValidationError({"subject": "Subject is required."})
        if len(subject) > SUBJECT_MAX_LENGTH or len(body) > BODY_MAX_LENGTH:
            raise ValidationError({"body": "Message is too long."})

    if urgent:
        if user.role not in URGENT_OVERRIDE_ROLES:
            raise PermissionDenied("Your role cannot send outside the send window.")
        if not reason:
            raise ValidationError({"reason": "Reason is required."})
    else:
        reason = ""

    if not (patient.is_active and patient.health_center.is_active):
        raise ValidationError({"detail": "Patient or health center is inactive."})
    # Fresh query: consent may have changed since the patient was loaded.
    if not PatientPreference.objects.filter(
        patient=patient, consent_status=PatientPreference.Consent.GRANTED
    ).exists():
        raise ValidationError({"detail": "Patient has not given consent to messages."})

    row, _ = enqueue(
        health_center=patient.health_center,
        patient=patient,
        kind=MessageTemplate.Kind.MANUAL,
        channel=channel,
        recipient=_recipient(patient, channel),
        recipient_name=patient.full_name,
        subject=subject,
        body=body,
    )
    row.sent_by = user
    row.urgent_override = urgent
    row.override_reason = reason
    row.save(
        update_fields=["sent_by", "urgent_override", "override_reason", "updated_at"]
    )
    return row
