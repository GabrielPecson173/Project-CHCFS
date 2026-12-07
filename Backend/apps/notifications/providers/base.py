from dataclasses import dataclass
from typing import Protocol


class ProviderError(Exception):
    """Send failed. `retryable` tells the queue whether another try can help."""

    def __init__(self, message: str, *, retryable: bool) -> None:
        super().__init__(message)
        self.retryable = retryable


class InvalidRecipient(ProviderError):
    def __init__(self, message: str) -> None:
        super().__init__(message, retryable=False)


class ProviderNotConfigured(ProviderError):
    def __init__(self, message: str) -> None:
        super().__init__(message, retryable=False)


@dataclass(frozen=True, slots=True)
class SendResult:
    provider: str
    # Id the provider uses in status webhooks.
    provider_message_id: str


class SmsProvider(Protocol):
    name: str

    def send(self, *, to: str, body: str, reference: str) -> SendResult: ...


class EmailProvider(Protocol):
    name: str

    def send(
        self, *, to: str, to_name: str, subject: str, body: str, reference: str
    ) -> SendResult: ...
