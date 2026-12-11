from datetime import date

from django.test import TestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from apps.health_centers.models import HealthCenter
from apps.notifications.checks import check_sms_provider
from apps.notifications.models import InboundEvent, InboundMessage, Notification, SmsLine
from apps.notifications.providers import get_sms_provider
from apps.notifications.providers.base import ProviderNotConfigured
from apps.patients.models import Patient

Status = Notification.Status
SMS_SECRET = "sms-secret"
BREVO_SECRET = "brevo-secret"


@override_settings(
    SMSGATE_WEBHOOK_SECRET=SMS_SECRET, BREVO_WEBHOOK_SECRET=BREVO_SECRET
)
class WebhookTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.center = HealthCenter.objects.create(
            name="Center A", barangay="B", municipality="M", province="P"
        )
        cls.patient = Patient.objects.create(
            health_center=cls.center,
            number=1,
            first_name="Ana",
            last_name="Cruz",
            date_of_birth=date(1990, 1, 1),
            contact_number="09171234567",
        )

    def setUp(self):
        self.client = APIClient()

    def sent_row(self, *, channel="sms", provider_message_id="prov-1") -> Notification:
        return Notification.objects.create(
            health_center=self.center,
            patient=self.patient,
            kind="booking_notice",
            channel=channel,
            recipient="09171234567",
            body="Hello",
            status=Status.SENT,
            provider_message_id=provider_message_id,
        )

    def post(self, name: str, data, secret: str | None = None, **extra):
        headers = {"HTTP_X_WEBHOOK_SECRET": secret} if secret is not None else {}
        return self.client.post(
            reverse(f"notifications:{name}"), data, format="json", **headers, **extra
        )


class SmsGateTests(WebhookTestCase):
    def event(self, event="sms:delivered", event_id="evt-1", **payload):
        return {
            "id": event_id,
            "event": event,
            "payload": {"messageId": "prov-1", **payload},
        }

    def test_no_secret_rejected(self):
        response = self.post("webhook-smsgate", self.event())
        self.assertEqual(response.status_code, 403)
        self.assertEqual(InboundEvent.objects.count(), 0)

    def test_wrong_secret_rejected(self):
        response = self.post("webhook-smsgate", self.event(), secret="nope")
        self.assertEqual(response.status_code, 403)

    def test_unset_secret_rejects_everything(self):
        with override_settings(SMSGATE_WEBHOOK_SECRET=""):
            response = self.post("webhook-smsgate", self.event(), secret="")
        self.assertEqual(response.status_code, 403)

    def test_query_token_accepted(self):
        row = self.sent_row()
        url = reverse("notifications:webhook-smsgate")
        response = self.client.post(
            f"{url}?token={SMS_SECRET}", self.event(), format="json"
        )
        self.assertEqual(response.status_code, 200)
        row.refresh_from_db()
        self.assertEqual(row.status, Status.DELIVERED)

    def test_delivered(self):
        row = self.sent_row()
        response = self.post(
            "webhook-smsgate",
            self.event(deliveredAt="2026-12-07T10:00:00.000+08:00"),
            secret=SMS_SECRET,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["new"], 1)
        row.refresh_from_db()
        self.assertEqual(row.status, Status.DELIVERED)
        self.assertEqual(row.delivered_at.isoformat(), "2026-12-07T02:00:00+00:00")
        event = InboundEvent.objects.get()
        self.assertEqual(event.outcome, InboundEvent.Outcome.MATCHED)
        self.assertEqual(event.notification, row)
        self.assertEqual(event.payload, {})

    def test_matches_our_reference(self):
        row = self.sent_row(provider_message_id="other")
        payload = self.event()
        payload["payload"]["messageId"] = row.reference
        self.post("webhook-smsgate", payload, secret=SMS_SECRET)
        row.refresh_from_db()
        self.assertEqual(row.status, Status.DELIVERED)

    def test_failed(self):
        row = self.sent_row()
        self.post(
            "webhook-smsgate",
            self.event("sms:failed", reason="Handset off"),
            secret=SMS_SECRET,
        )
        row.refresh_from_db()
        self.assertEqual(row.status, Status.FAILED)
        self.assertEqual(row.last_error, "Handset off")

    def test_repeat_event_applied_once(self):
        self.sent_row()
        self.post("webhook-smsgate", self.event(), secret=SMS_SECRET)
        response = self.post("webhook-smsgate", self.event(), secret=SMS_SECRET)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["duplicate"], 1)
        self.assertEqual(InboundEvent.objects.count(), 1)

    def test_same_event_id_other_provider_is_new(self):
        InboundEvent.objects.create(provider="brevo", event_id="evt-1", event_type="x")
        self.sent_row()
        response = self.post("webhook-smsgate", self.event(), secret=SMS_SECRET)
        self.assertEqual(response.data["new"], 1)

    def test_unknown_message(self):
        response = self.post("webhook-smsgate", self.event(), secret=SMS_SECRET)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            InboundEvent.objects.get().outcome, InboundEvent.Outcome.UNMATCHED
        )



    def test_line_query_parameter_routes_to_selected_line(self):
        line = SmsLine.objects.create(
            key="clinic-line",
            provider="smsgate",
            health_center=self.center,
        )
        data = {
            "id": "evt-line",
            "event": "sms:received",
            "payload": {
                "messageId": "in-line",
                "message": "Hello",
                "phoneNumber": "+639171234567",
            },
        }
        response = self.client.post(
            f"{reverse('notifications:webhook-smsgate')}?line=clinic-line",
            data,
            format="json",
            HTTP_X_WEBHOOK_SECRET=SMS_SECRET,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(InboundMessage.objects.get().conversation.line, line)

    def test_received_is_stored(self):
        data = {
            "id": "evt-9",
            "event": "sms:received",
            "payload": {
                "messageId": "in-1",
                "message": "Yes",
                "phoneNumber": "+639171234567",
            },
        }
        self.post("webhook-smsgate", data, secret=SMS_SECRET)
        event = InboundEvent.objects.get()
        self.assertEqual(event.outcome, InboundEvent.Outcome.STORED)
        self.assertEqual(event.payload["payload"]["message"], "Yes")
        self.assertIsNone(event.notification)

    def test_other_event_ignored(self):
        row = self.sent_row()
        self.post("webhook-smsgate", self.event("sms:sent"), secret=SMS_SECRET)
        row.refresh_from_db()
        self.assertEqual(row.status, Status.SENT)
        self.assertEqual(
            InboundEvent.objects.get().outcome, InboundEvent.Outcome.IGNORED
        )

    def test_missing_event_id_still_dedupes(self):
        self.sent_row()
        data = self.event()
        del data["id"]
        self.post("webhook-smsgate", data, secret=SMS_SECRET)
        self.post("webhook-smsgate", data, secret=SMS_SECRET)
        self.assertEqual(InboundEvent.objects.count(), 1)

    def test_bad_shape_counted_invalid(self):
        response = self.post("webhook-smsgate", {"nope": 1}, secret=SMS_SECRET)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["invalid"], 1)
        self.assertEqual(InboundEvent.objects.count(), 0)


class BrevoTests(WebhookTestCase):
    MESSAGE_ID = "<202612070930.1@smtp-relay.mailin.fr>"

    def event(self, event="delivered", **extra):
        return {
            "event": event,
            "email": "ana@example.com",
            "id": 26224,
            "message-id": self.MESSAGE_ID,
            "ts_event": 1796637000,
            "ts_epoch": 1796637000123,
            **extra,
        }

    def row(self):
        return self.sent_row(channel="email", provider_message_id=self.MESSAGE_ID)

    def test_no_secret_rejected(self):
        response = self.post("webhook-brevo", self.event())
        self.assertEqual(response.status_code, 403)

    def test_delivered(self):
        row = self.row()
        response = self.post("webhook-brevo", self.event(), secret=BREVO_SECRET)
        self.assertEqual(response.status_code, 200)
        row.refresh_from_db()
        self.assertEqual(row.status, Status.DELIVERED)
        self.assertEqual(int(row.delivered_at.timestamp()), 1796637000)

    def test_hard_bounce_snake_case(self):
        row = self.row()
        self.post(
            "webhook-brevo",
            self.event("hard_bounce", reason="mailbox full"),
            secret=BREVO_SECRET,
        )
        row.refresh_from_db()
        self.assertEqual(row.status, Status.FAILED)
        self.assertIn("mailbox full", row.last_error)

    def test_hard_bounce_camel_case(self):
        row = self.row()
        self.post("webhook-brevo", self.event("hardBounce"), secret=BREVO_SECRET)
        row.refresh_from_db()
        self.assertEqual(row.status, Status.FAILED)

    def test_soft_bounce_ignored(self):
        row = self.row()
        self.post("webhook-brevo", self.event("soft_bounce"), secret=BREVO_SECRET)
        row.refresh_from_db()
        self.assertEqual(row.status, Status.SENT)
        self.assertEqual(
            InboundEvent.objects.get().outcome, InboundEvent.Outcome.IGNORED
        )

    def test_match_by_tag(self):
        row = self.sent_row(channel="email", provider_message_id="different")
        data = self.event(tags=[f"ref-{row.reference}"])
        self.post("webhook-brevo", data, secret=BREVO_SECRET)
        row.refresh_from_db()
        self.assertEqual(row.status, Status.DELIVERED)

    def test_repeat_event_applied_once(self):
        self.row()
        self.post("webhook-brevo", self.event(), secret=BREVO_SECRET)
        response = self.post("webhook-brevo", self.event(), secret=BREVO_SECRET)
        self.assertEqual(response.data["duplicate"], 1)
        self.assertEqual(InboundEvent.objects.count(), 1)

    def test_other_event_for_same_message_is_new(self):
        self.row()
        self.post("webhook-brevo", self.event(), secret=BREVO_SECRET)
        self.post("webhook-brevo", self.event("opened"), secret=BREVO_SECRET)
        self.assertEqual(InboundEvent.objects.count(), 2)

    def test_batched_list(self):
        self.row()
        data = [self.event(), self.event("opened")]
        response = self.post("webhook-brevo", data, secret=BREVO_SECRET)
        self.assertEqual(response.data["new"], 2)


class SmsProviderSelectionTests(TestCase):
    def test_smsgate_remains_default_provider(self):
        with override_settings(SMS_PROVIDER="smsgate"):
            self.assertEqual(get_sms_provider().name, "smsgate")
            self.assertEqual(check_sms_provider(None), [])

    def test_unknown_provider_is_rejected_and_reported(self):
        with override_settings(SMS_PROVIDER="unknown"):
            with self.assertRaises(ProviderNotConfigured):
                get_sms_provider()
            errors = check_sms_provider(None)
        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0].id, "notifications.E001")
