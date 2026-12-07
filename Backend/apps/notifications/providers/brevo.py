import html

import httpx
from django.conf import settings

from apps.notifications.providers.base import (
    InvalidRecipient,
    ProviderError,
    ProviderNotConfigured,
    SendResult,
)

NAME = "brevo"
BREVO_URL = "https://api.brevo.com/v3/smtp/email"
_RETRYABLE_STATUS = frozenset({408, 425, 429})


def _to_html(text: str) -> str:
    return "<p>" + html.escape(text).replace("\n\n", "</p><p>").replace("\n", "<br>") + "</p>"


class BrevoProvider:
    name = NAME

    def __init__(self, client: httpx.Client | None = None) -> None:
        self._client = client

    def send(
        self, *, to: str, to_name: str, subject: str, body: str, reference: str
    ) -> SendResult:
        api_key = settings.BREVO_API_KEY
        sender_email = settings.BREVO_SENDER_EMAIL
        if not (api_key and sender_email):
            raise ProviderNotConfigured("Brevo is not configured.")

        address = to.strip()
        if "@" not in address or any(char.isspace() for char in address):
            raise InvalidRecipient("Not a valid email address.")

        recipient = {"email": address}
        if to_name.strip():
            recipient["name"] = to_name.strip()
        payload = {
            "sender": {"email": sender_email, "name": settings.BREVO_SENDER_NAME},
            "to": [recipient],
            "subject": subject,
            "textContent": body,
            "htmlContent": _to_html(body),
            "tags": [f"ref-{reference}"[:100]],
        }
        try:
            with self._client or httpx.Client(
                timeout=settings.NOTIFICATIONS_HTTP_TIMEOUT
            ) as client:
                response = client.post(BREVO_URL, json=payload, headers={"api-key": api_key})
        except httpx.HTTPError as error:
            raise ProviderError(
                f"Brevo request failed: {type(error).__name__}.", retryable=True
            ) from error

        if not response.is_success:
            status = response.status_code
            raise ProviderError(
                f"Brevo rejected the message (HTTP {status}).",
                retryable=status >= 500 or status in _RETRYABLE_STATUS,
            )

        message_id = _message_id(response)
        if message_id is None:
            # Sent, but webhooks cannot be matched. Not worth a retry (would double send).
            message_id = reference
        return SendResult(provider=NAME, provider_message_id=message_id)


def _message_id(response: httpx.Response) -> str | None:
    try:
        data = response.json()
    except ValueError:
        return None
    value = data.get("messageId") if isinstance(data, dict) else None
    return value if isinstance(value, str) and value else None
