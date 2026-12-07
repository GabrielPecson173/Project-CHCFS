import httpx
from django.conf import settings

from apps.notifications.providers.base import (
    ProviderError,
    ProviderNotConfigured,
    SendResult,
)
from apps.notifications.providers.phone import normalize_ph_mobile

NAME = "smsgate"
# Rate limit, timeout and request errors may clear. Other 4xx will not.
_RETRYABLE_STATUS = frozenset({408, 425, 429})


class SmsGateProvider:
    name = NAME

    def __init__(self, client: httpx.Client | None = None) -> None:
        self._client = client

    def send(self, *, to: str, body: str, reference: str) -> SendResult:
        url = settings.SMSGATE_URL
        username = settings.SMSGATE_USERNAME
        password = settings.SMSGATE_PASSWORD
        if not (url and username and password):
            raise ProviderNotConfigured("SMSGate is not configured.")

        payload = {
            # Our reference doubles as SMSGate's message id, so webhooks can match it.
            "id": reference,
            "textMessage": {"text": body},
            "phoneNumbers": [normalize_ph_mobile(to)],
            "withDeliveryReport": True,
        }
        try:
            with self._client or httpx.Client(
                timeout=settings.NOTIFICATIONS_HTTP_TIMEOUT
            ) as client:
                response = client.post(url, json=payload, auth=(username, password))
        except httpx.HTTPError as error:
            raise ProviderError(
                f"SMSGate request failed: {type(error).__name__}.", retryable=True
            ) from error

        if not response.is_success:
            status = response.status_code
            raise ProviderError(
                f"SMSGate rejected the message (HTTP {status}).",
                retryable=status >= 500 or status in _RETRYABLE_STATUS,
            )
        return SendResult(provider=NAME, provider_message_id=_message_id(response, reference))


def _message_id(response: httpx.Response, fallback: str) -> str:
    try:
        data = response.json()
    except ValueError:
        return fallback
    value = data.get("id") if isinstance(data, dict) else None
    return value if isinstance(value, str) and value else fallback
