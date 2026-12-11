from datetime import date

from django.test import TestCase

from apps.accounts.models import User
from apps.health_centers.models import HealthCenter
from apps.notifications.conversations import backfill_conversations
from apps.notifications.inbound import parse_smsgate, record_event
from apps.notifications.models import (
    Conversation,
    InboundEvent,
    InboundMessage,
    Notification,
    SmsLine,
)
from apps.patients.models import Patient, PatientPreference


class ConversationRoutingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.center = HealthCenter.objects.create(
            name="Routing Center", barangay="B", municipality="M", province="P"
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
        SmsLine.objects.all().update(is_active=False)

    def receive(self, event_id, phone="+639171234567", body="Hello", line_key=""):
        data = {
            "id": event_id,
            "event": "sms:received",
            "payload": {
                "messageId": f"in-{event_id}",
                "message": body,
                "phoneNumber": phone,
            },
        }
        event, created = record_event(
            provider="smsgate",
            parsed=parse_smsgate(data),
            data=data,
            line_key=line_key,
        )
        self.assertTrue(created)
        return event.message, event

    def test_single_active_line_is_safe_fallback(self):
        line = SmsLine.objects.create(key="only-line", provider="smsgate")
        message, event = self.receive("one", line_key="unknown-key")
        self.assertEqual(message.conversation.line, line)
        self.assertEqual(message.conversation.patient, self.patient)
        self.assertEqual(event.outcome, InboundEvent.Outcome.STORED)

    def test_multiple_active_lines_without_key_stay_unrouted(self):
        SmsLine.objects.create(key="line-a", provider="smsgate")
        SmsLine.objects.create(key="line-b", provider="smsgate")
        message, event = self.receive("two", body="STOP")
        self.assertIsNone(message.conversation)
        self.assertEqual(event.outcome, InboundEvent.Outcome.UNMATCHED)
        self.assertEqual(event.payload["payload"]["message"], "STOP")
        self.patient.refresh_from_db()
        self.assertEqual(
            self.patient.preference.consent_status,
            PatientPreference.Consent.DECLINED,
        )

    def test_explicit_line_key_resolves_when_multiple_lines_exist(self):
        first = SmsLine.objects.create(key="line-a", provider="smsgate")
        SmsLine.objects.create(key="line-b", provider="smsgate")
        message, event = self.receive("three", line_key=first.key)
        self.assertEqual(message.conversation.line, first)
        self.assertEqual(event.outcome, InboundEvent.Outcome.STORED)

    def test_existing_conversation_receives_later_message(self):
        line = SmsLine.objects.create(key="shared", provider="smsgate")
        first, _ = self.receive("four", line_key=line.key, body="First")
        second, _ = self.receive("five", line_key=line.key, body="Second")
        self.assertEqual(first.conversation_id, second.conversation_id)
        first.conversation.refresh_from_db()
        self.assertEqual(first.conversation.last_preview, "Second")
        self.assertEqual(
            first.conversation.inbound_messages.count(),
            2,
        )


class ConversationBackfillTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.center_a = HealthCenter.objects.create(
            name="Backfill A", barangay="B", municipality="M", province="P"
        )
        cls.center_b = HealthCenter.objects.create(
            name="Backfill B", barangay="B", municipality="M", province="P"
        )
        cls.nurse = User.objects.create_user(
            username="backfill_nurse",
            email="backfill@example.com",
            password="x",
            role=User.Role.NURSE_MIDWIFE,
            health_center=cls.center_a,
        )
        cls.other_nurse = User.objects.create_user(
            username="backfill_other",
            email="other@example.com",
            password="x",
            role=User.Role.NURSE_MIDWIFE,
            health_center=cls.center_a,
        )

    def patient(self, center, number, phone):
        return Patient.objects.create(
            health_center=center,
            number=number,
            first_name=f"Patient{number}",
            last_name="Test",
            date_of_birth=date(1990, 1, 1),
            contact_number=phone,
        )

    def inbound(self, event_id, phone, center, patient=None, read_by=None):
        event = InboundEvent.objects.create(
            provider="smsgate",
            event_id=event_id,
            event_type="sms:received",
            outcome=InboundEvent.Outcome.STORED,
            payload={},
        )
        return InboundMessage.objects.create(
            event=event,
            phone=phone,
            body="Inbound",
            health_center=center,
            patient=patient,
            read_by=read_by,
        )

    def test_mixed_centers_become_unrouted(self):
        patient_a = self.patient(self.center_a, 1, "09171111111")
        patient_b = self.patient(self.center_b, 1, "09171111111")
        self.inbound("mixed-a", "+639171111111", self.center_a, patient_a)
        self.inbound("mixed-b", "+639171111111", self.center_b, patient_b)

        backfill_conversations()
        conversation = Conversation.objects.get(contact_phone="+639171111111")
        self.assertIsNone(conversation.health_center)
        self.assertIsNone(conversation.patient)
        self.assertEqual(conversation.inbound_messages.count(), 2)

    def test_ambiguous_current_patient_match_keeps_center_but_unlinks_patient(self):
        first = self.patient(self.center_a, 2, "09172222222")
        self.patient(self.center_a, 3, "09172222222")
        self.inbound("ambiguous", "+639172222222", self.center_a, first)

        backfill_conversations()
        conversation = Conversation.objects.get(contact_phone="+639172222222")
        self.assertEqual(conversation.health_center, self.center_a)
        self.assertIsNone(conversation.patient)

    def test_read_by_is_not_used_as_owner(self):
        patient = self.patient(self.center_a, 4, "09173333333")
        self.inbound(
            "read-only",
            "+639173333333",
            self.center_a,
            patient,
            read_by=self.other_nurse,
        )
        backfill_conversations()
        conversation = Conversation.objects.get(contact_phone="+639173333333")
        self.assertIsNone(conversation.assigned_to)

    def test_manual_outbound_sent_by_is_backfill_owner(self):
        patient = self.patient(self.center_a, 5, "09174444444")
        self.inbound("owned", "+639174444444", self.center_a, patient)
        Notification.objects.create(
            health_center=self.center_a,
            patient=patient,
            kind="manual",
            channel=Notification.Channel.SMS,
            recipient="+639174444444",
            body="Outbound",
            sent_by=self.nurse,
        )
        backfill_conversations()
        conversation = Conversation.objects.get(contact_phone="+639174444444")
        self.assertEqual(conversation.assigned_to, self.nurse)
        self.assertEqual(conversation.created_by, self.nurse)
