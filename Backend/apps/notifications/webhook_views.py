import hmac
from collections import Counter
from collections.abc import Callable
from typing import Any

from django.conf import settings
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.notifications import inbound

MAX_EVENTS_PER_CALL = 100
SECRET_HEADER = "X-Webhook-Secret"
SECRET_PARAM = "token"


class ProviderWebhookView(APIView):
    """Public endpoint. Auth is a shared secret, not a session."""

    authentication_classes = []
    permission_classes = [AllowAny]
    http_method_names = ["post", "options"]

    provider: str
    secret_setting: str
    parser: Callable[[dict[str, Any]], inbound.ParsedEvent | None]

    def check_secret(self, request: Request) -> None:
        expected: str = getattr(settings, self.secret_setting)
        given = request.headers.get(SECRET_HEADER) or request.query_params.get(
            SECRET_PARAM, ""
        )
        # Unset secret rejects everything.
        if not expected or not hmac.compare_digest(given.encode(), expected.encode()):
            raise PermissionDenied("Invalid webhook secret.")

    def post(self, request: Request) -> Response:
        self.check_secret(request)
        body = request.data
        items = body if isinstance(body, list) else [body]
        counts: Counter[str] = Counter()
        for item in items[:MAX_EVENTS_PER_CALL]:
            parsed = self.parser(item) if isinstance(item, dict) else None
            if parsed is None:
                counts["invalid"] += 1
                continue
            _, created = inbound.record_event(
                provider=self.provider,
                parsed=parsed,
                data=item,
                line_key=(
                    request.query_params.get("line", "").strip()
                    if self.provider == inbound.SMSGATE
                    else ""
                ),
            )
            counts["new" if created else "duplicate"] += 1
        return Response({"status": "ok", **counts})


class SmsGateWebhookView(ProviderWebhookView):
    provider = inbound.SMSGATE
    secret_setting = "SMSGATE_WEBHOOK_SECRET"
    parser = staticmethod(inbound.parse_smsgate)


class BrevoWebhookView(ProviderWebhookView):
    provider = inbound.BREVO
    secret_setting = "BREVO_WEBHOOK_SECRET"
    parser = staticmethod(inbound.parse_brevo)
