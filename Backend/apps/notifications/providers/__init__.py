"""Provider-independent sending. Callers use send_sms and send_email only."""

from apps.notifications.providers.base import (
    EmailProvider,
    InvalidRecipient,
    ProviderError,
    ProviderNotConfigured,
    SendResult,
    SmsProvider,
)
from apps.notifications.providers.brevo import BrevoProvider
from apps.notifications.providers.phone import normalize_ph_mobile
from apps.notifications.providers.smsgate import SmsGateProvider

__all__ = [
    "InvalidRecipient",
    "ProviderError",
    "ProviderNotConfigured",
    "SendResult",
    "get_email_provider",
    "get_sms_provider",
    "normalize_ph_mobile",
    "send_email",
    "send_sms",
]


def get_sms_provider() -> SmsProvider:
    return SmsGateProvider()


def get_email_provider() -> EmailProvider:
    return BrevoProvider()


def send_sms(*, to: str, body: str, reference: str) -> SendResult:
    """`reference` is our own unique message id. Raises ProviderError."""
    return get_sms_provider().send(to=to, body=body, reference=reference)


def send_email(
    *, to: str, subject: str, body: str, reference: str, to_name: str = ""
) -> SendResult:
    """`reference` is our own unique message id. Raises ProviderError."""
    return get_email_provider().send(
        to=to, to_name=to_name, subject=subject, body=body, reference=reference
    )
