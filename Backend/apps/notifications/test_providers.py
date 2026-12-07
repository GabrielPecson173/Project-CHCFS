import json

import httpx
from django.test import SimpleTestCase, override_settings

from apps.notifications.providers import (
    InvalidRecipient,
    ProviderError,
    ProviderNotConfigured,
    normalize_ph_mobile,
)
from apps.notifications.providers.brevo import BrevoProvider
from apps.notifications.providers.smsgate import SmsGateProvider

SMS_SETTINGS = {
    "SMSGATE_URL": "https://sms.example.test/messages",
    "SMSGATE_USERNAME": "user",
    "SMSGATE_PASSWORD": "pass",
}
EMAIL_SETTINGS = {
    "BREVO_API_KEY": "key",
    "BREVO_SENDER_EMAIL": "from@example.test",
    "BREVO_SENDER_NAME": "CHCFS",
}


def client_for(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


class PhoneTests(SimpleTestCase):
    def test_valid_forms(self):
        for raw in (
            "09171234567",
            "9171234567",
            "639171234567",
            "+639171234567",
            "+63 917-123-4567",
            "(0917) 123 4567",
        ):
            self.assertEqual(normalize_ph_mobile(raw), "+639171234567", raw)

    def test_invalid_forms(self):
        for raw in ("", "0281234567", "+14155550123", "0917123456", "09171234567890", "abc"):
            with self.assertRaises(InvalidRecipient, msg=raw):
                normalize_ph_mobile(raw)


@override_settings(**SMS_SETTINGS)
class SmsGateTests(SimpleTestCase):
    def test_success_sends_expected_request(self):
        seen = {}

        def handler(request: httpx.Request) -> httpx.Response:
            seen["body"] = json.loads(request.content)
            seen["auth"] = request.headers["authorization"]
            return httpx.Response(202, json={"id": "gate-1", "state": "Pending"})

        result = SmsGateProvider(client_for(handler)).send(
            to="09171234567", body="Hi", reference="ref-1"
        )
        self.assertEqual(result.provider_message_id, "gate-1")
        self.assertEqual(seen["body"]["phoneNumbers"], ["+639171234567"])
        self.assertEqual(seen["body"]["textMessage"], {"text": "Hi"})
        self.assertEqual(seen["body"]["id"], "ref-1")
        self.assertTrue(seen["auth"].startswith("Basic "))

    def test_missing_id_falls_back_to_reference(self):
        provider = SmsGateProvider(client_for(lambda request: httpx.Response(200, text="ok")))
        result = provider.send(to="09171234567", body="Hi", reference="ref-2")
        self.assertEqual(result.provider_message_id, "ref-2")

    def test_error_classification(self):
        cases = {400: False, 401: False, 404: False, 429: True, 500: True, 503: True}
        for status, retryable in cases.items():
            provider = SmsGateProvider(
                client_for(lambda request, status=status: httpx.Response(status))
            )
            with self.assertRaises(ProviderError) as caught:
                provider.send(to="09171234567", body="Hi", reference="r")
            self.assertEqual(caught.exception.retryable, retryable, status)

    def test_network_error_is_retryable(self):
        def handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectTimeout("slow")

        with self.assertRaises(ProviderError) as caught:
            SmsGateProvider(client_for(handler)).send(
                to="09171234567", body="Hi", reference="r"
            )
        self.assertTrue(caught.exception.retryable)

    def test_bad_number_never_calls_api(self):
        def handler(request: httpx.Request) -> httpx.Response:
            raise AssertionError("must not be called")

        with self.assertRaises(InvalidRecipient):
            SmsGateProvider(client_for(handler)).send(to="123", body="Hi", reference="r")

    @override_settings(SMSGATE_PASSWORD="")
    def test_not_configured(self):
        with self.assertRaises(ProviderNotConfigured):
            SmsGateProvider().send(to="09171234567", body="Hi", reference="r")


@override_settings(**EMAIL_SETTINGS)
class BrevoTests(SimpleTestCase):
    def send(self, handler, **overrides):
        args = {
            "to": "pat@example.test",
            "to_name": "Pat",
            "subject": "S",
            "body": "Line <1>\n\nLine 2",
            "reference": "ref-1",
        } | overrides
        return BrevoProvider(client_for(handler)).send(**args)

    def test_success_sends_expected_request(self):
        seen = {}

        def handler(request: httpx.Request) -> httpx.Response:
            seen["body"] = json.loads(request.content)
            seen["key"] = request.headers["api-key"]
            return httpx.Response(201, json={"messageId": "<abc@relay>"})

        result = self.send(handler)
        self.assertEqual(result.provider_message_id, "<abc@relay>")
        self.assertEqual(seen["key"], "key")
        self.assertEqual(seen["body"]["to"], [{"email": "pat@example.test", "name": "Pat"}])
        self.assertEqual(seen["body"]["sender"]["email"], "from@example.test")
        self.assertIn("&lt;1&gt;", seen["body"]["htmlContent"])
        self.assertIn("</p><p>", seen["body"]["htmlContent"])

    def test_error_classification(self):
        for status, retryable in {400: False, 401: False, 429: True, 502: True}.items():
            with self.assertRaises(ProviderError) as caught:
                self.send(lambda request, status=status: httpx.Response(status))
            self.assertEqual(caught.exception.retryable, retryable, status)

    def test_bad_address(self):
        with self.assertRaises(InvalidRecipient):
            self.send(lambda request: httpx.Response(201), to="not-an-email")

    @override_settings(BREVO_API_KEY="")
    def test_not_configured(self):
        with self.assertRaises(ProviderNotConfigured):
            BrevoProvider().send(to="a@b.c", to_name="", subject="S", body="B", reference="r")
