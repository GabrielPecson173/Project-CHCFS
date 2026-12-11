from datetime import date, datetime
from zoneinfo import ZoneInfo

from django.test import TestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.health_centers.models import HealthCenter
from apps.notifications.models import InboundMessage, MessageTemplate, Notification
from apps.notifications.queue import _window_reopens_at
from apps.patients.models import Patient, PatientPreference

Status = Notification.Status
SECRET = "sms-secret"


@override_settings(SMSGATE_WEBHOOK_SECRET=SECRET)
class InboxTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.center_a = HealthCenter.objects.create(
            name="Center A", barangay="B", municipality="M", province="P"
        )
        cls.center_b = HealthCenter.objects.create(
            name="Center B", barangay="B", municipality="M", province="P"
        )
        cls.admin = User.objects.create_user(
            username="sysadmin",
            email="sys@example.com",
            password="x",
            role=User.Role.SYSTEM_ADMIN,
        )
        cls.nurse_a = User.objects.create_user(
            username="nurse_a",
            email="a@example.com",
            password="x",
            role=User.Role.NURSE_MIDWIFE,
            health_center=cls.center_a,
        )
        cls.nurse_b = User.objects.create_user(
            username="nurse_b",
            email="b@example.com",
            password="x",
            role=User.Role.NURSE_MIDWIFE,
            health_center=cls.center_b,
        )
        cls.bhw = User.objects.create_user(
            username="bhw",
            email="bhw@example.com",
            password="x",
            role=User.Role.BHW,
            health_center=cls.center_a,
        )
        cls.ana = cls.make_patient(cls.center_a, 1, "Ana", "0917 123 4567", cls.bhw)
        cls.ben = cls.make_patient(cls.center_b, 1, "Ben", "09189876543")

    @staticmethod
    def make_patient(center, number, first_name, contact, bhw=None) -> Patient:
        return Patient.objects.create(
            health_center=center,
            number=number,
            first_name=first_name,
            last_name="Cruz",
            date_of_birth=date(1990, 1, 1),
            contact_number=contact,
            assigned_bhw=bhw,
        )

    def setUp(self):
        self.client = APIClient()

    def receive(self, phone: str, body: str, event_id: str = "evt-1", **payload):
        data = {
            "id": event_id,
            "event": "sms:received",
            "payload": {
                "messageId": f"in-{event_id}",
                "message": body,
                "phoneNumber": phone,
                **payload,
            },
        }
        response = self.client.post(
            reverse("notifications:webhook-smsgate"),
            data,
            format="json",
            HTTP_X_WEBHOOK_SECRET=SECRET,
        )
        self.assertEqual(response.status_code, 200)
        return InboundMessage.objects.get(event__event_id=event_id)

    def as_user(self, user: User) -> APIClient:
        self.client.force_authenticate(user)
        return self.client


class ReceiveTests(InboxTestCase):
    def test_matches_patient_across_number_formats(self):
        message = self.receive(
            "+639171234567", "Hello", receivedAt="2026-12-07T10:00:00.000+08:00"
        )
        self.assertEqual(message.patient, self.ana)
        self.assertEqual(message.health_center, self.center_a)
        self.assertEqual(message.phone, "+639171234567")
        self.assertIsNone(message.read_at)
        self.assertEqual(message.received_at.isoformat(), "2026-12-07T02:00:00+00:00")

    def test_unknown_sender_is_unmatched(self):
        message = self.receive("+639175550000", "Hello")
        self.assertIsNone(message.patient)
        self.assertIsNone(message.health_center)

    def test_non_ph_sender_kept_raw(self):
        message = self.receive("+14155550000", "Hello")
        self.assertIsNone(message.patient)
        self.assertEqual(message.phone, "+14155550000")

    def test_shared_number_same_center_links_center_only(self):
        self.make_patient(self.center_a, 2, "Carla", "09171234567")
        message = self.receive("+639171234567", "Hello")
        self.assertIsNone(message.patient)
        self.assertEqual(message.health_center, self.center_a)

    def test_shared_number_two_centers_links_nothing(self):
        self.make_patient(self.center_b, 2, "Dan", "09171234567")
        message = self.receive("+639171234567", "Hello")
        self.assertIsNone(message.patient)
        self.assertIsNone(message.health_center)

    def test_inactive_patient_not_matched(self):
        Patient.objects.filter(pk=self.ana.pk).update(is_active=False)
        message = self.receive("+639171234567", "Hello")
        self.assertIsNone(message.patient)

    def test_repeat_event_makes_one_message(self):
        self.receive("+639171234567", "Hello")
        self.receive("+639171234567", "Hello")
        self.assertEqual(InboundMessage.objects.count(), 1)


class OptOutTests(InboxTestCase):
    def queued(self, channel="sms") -> Notification:
        return Notification.objects.create(
            health_center=self.center_a,
            patient=self.ana,
            kind="booking_notice",
            channel=channel,
            recipient="x",
            body="Hi",
        )

    def test_stop_declines_consent_and_cancels_queued_sms(self):
        PatientPreference.objects.create(
            patient=self.ana, consent_status=PatientPreference.Consent.GRANTED
        )
        sms, email = self.queued("sms"), self.queued("email")
        message = self.receive("+639171234567", " Stop. ")
        self.assertTrue(message.is_opt_out)
        preference = PatientPreference.objects.get(patient=self.ana)
        self.assertEqual(preference.consent_status, PatientPreference.Consent.DECLINED)
        self.assertIsNone(preference.consent_recorded_by)
        sms.refresh_from_db()
        email.refresh_from_db()
        self.assertEqual(sms.status, Status.CANCELLED)
        self.assertEqual(email.status, Status.QUEUED)
        self.assertTrue(
            AuditLog.objects.filter(
                actor=None, target_type=PatientPreference._meta.label
            ).exists()
        )

    def test_stop_without_preference_row_creates_declined(self):
        self.receive("+639171234567", "huwag na")
        preference = PatientPreference.objects.get(patient=self.ana)
        self.assertEqual(preference.consent_status, PatientPreference.Consent.DECLINED)

    def test_stop_applies_to_every_patient_on_the_number(self):
        other = self.make_patient(self.center_a, 2, "Carla", "09171234567")
        self.receive("+639171234567", "STOP")
        for patient in (self.ana, other):
            self.assertEqual(
                PatientPreference.objects.get(patient=patient).consent_status,
                PatientPreference.Consent.DECLINED,
            )

    def test_sentence_with_stop_is_not_opt_out(self):
        message = self.receive("+639171234567", "Please stop by tomorrow?")
        self.assertFalse(message.is_opt_out)
        self.assertFalse(PatientPreference.objects.filter(patient=self.ana).exists())

    def test_unmatched_stop_is_flagged_only(self):
        message = self.receive("+639175550000", "STOP")
        self.assertTrue(message.is_opt_out)
        self.assertEqual(PatientPreference.objects.count(), 0)


class InboxApiTests(InboxTestCase):
    def setUp(self):
        super().setUp()
        self.msg_a = self.receive("+639171234567", "From Ana", event_id="e1")
        self.msg_b = self.receive("+639189876543", "From Ben", event_id="e2")
        self.msg_none = self.receive("+639175550000", "Who?", event_id="e3")
        self.msg_a.conversation.assigned_to = self.nurse_a
        self.msg_a.conversation.save(update_fields=["assigned_to"])
        self.msg_b.conversation.assigned_to = self.nurse_b
        self.msg_b.conversation.save(update_fields=["assigned_to"])

    def ids(self, user: User, **params) -> set[int]:
        response = self.as_user(user).get(reverse("notifications:inbox-list"), params)
        self.assertEqual(response.status_code, 200)
        return {item["id"] for item in response.data["results"]}

    def test_requires_login(self):
        response = self.client.get(reverse("notifications:inbox-list"))
        self.assertEqual(response.status_code, 403)

    def test_scoping(self):
        # The legacy endpoint contains message bodies; sysadmins receive no
        # legacy rows and use the metadata-only conversation queue instead.
        self.assertEqual(self.ids(self.admin), set())
        self.assertEqual(self.ids(self.nurse_a), {self.msg_a.pk})
        self.assertEqual(self.ids(self.nurse_b), {self.msg_b.pk})

    def test_bhw_sees_assigned_patients_only(self):
        self.msg_a.conversation.assigned_to = self.bhw
        self.msg_a.conversation.save(update_fields=["assigned_to"])
        self.make_patient(self.center_a, 3, "Eve", "09191112222")
        self.receive("+639191112222", "From Eve", event_id="e4")
        self.assertEqual(self.ids(self.bhw), {self.msg_a.pk})

    def test_unread_filter(self):
        self.as_user(self.nurse_a).post(
            reverse("notifications:inbox-read", args=[self.msg_a.pk])
        )
        self.assertEqual(self.ids(self.nurse_a, unread="true"), set())
        self.assertEqual(self.ids(self.nurse_a, unread="false"), {self.msg_a.pk})
        self.assertEqual(self.ids(self.nurse_a), {self.msg_a.pk})

    def test_search(self):
        self.assertEqual(self.ids(self.nurse_a, search="Ana"), {self.msg_a.pk})
        self.assertEqual(self.ids(self.admin, search="Who"), set())

    def test_detail_hides_other_center(self):
        url = reverse("notifications:inbox-detail", args=[self.msg_b.pk])
        self.assertEqual(self.as_user(self.nurse_a).get(url).status_code, 404)
        self.assertEqual(self.as_user(self.nurse_b).get(url).status_code, 200)

    def test_read_is_idempotent(self):
        url = reverse("notifications:inbox-read", args=[self.msg_a.pk])
        first = self.as_user(self.nurse_a).post(url)
        self.assertTrue(first.data["is_read"])
        read_at = InboundMessage.objects.get(pk=self.msg_a.pk).read_at
        self.as_user(self.nurse_a).post(url)
        message = InboundMessage.objects.get(pk=self.msg_a.pk)
        self.assertEqual(message.read_at, read_at)
        self.assertEqual(message.read_by, self.nurse_a)

    def test_summary_counts_unread(self):
        response = self.as_user(self.nurse_a).get(reverse("notifications:summary"))
        self.assertEqual(response.data["unread_messages"], 1)
        self.as_user(self.nurse_a).post(
            reverse("notifications:inbox-read", args=[self.msg_a.pk])
        )
        response = self.as_user(self.nurse_a).get(reverse("notifications:summary"))
        self.assertEqual(response.data["unread_messages"], 0)


class ReplyTests(InboxTestCase):
    def setUp(self):
        super().setUp()
        self.message = self.receive("+639171234567", "Can I move my visit?")
        self.message.conversation.assigned_to = self.nurse_a
        self.message.conversation.save(update_fields=["assigned_to"])
        self.url = reverse("notifications:inbox-reply", args=[self.message.pk])

    def test_reply_queues_sms_and_marks_read(self):
        response = self.as_user(self.nurse_a).post(
            self.url, {"body": " Yes, come Friday. "}, format="json"
        )
        self.assertEqual(response.status_code, 201)
        row = Notification.objects.get()
        self.assertEqual(row.kind, MessageTemplate.Kind.REPLY)
        self.assertEqual(row.channel, Notification.Channel.SMS)
        self.assertEqual(row.recipient, "+639171234567")
        self.assertEqual(row.body, "Yes, come Friday.")
        self.assertEqual(row.status, Status.QUEUED)
        self.assertEqual(row.in_reply_to, self.message)
        self.assertEqual(row.patient, self.ana)
        self.assertEqual(len(response.data["replies"]), 1)
        self.assertTrue(response.data["is_read"])
        self.assertTrue(
            AuditLog.objects.filter(
                actor=self.nurse_a, target_type=Notification._meta.label
            ).exists()
        )

    def test_bhw_cannot_reply(self):
        response = self.as_user(self.bhw).post(self.url, {"body": "Hi"}, format="json")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(Notification.objects.count(), 0)

    def test_other_center_cannot_reply(self):
        response = self.as_user(self.nurse_b).post(
            self.url, {"body": "Hi"}, format="json"
        )
        self.assertEqual(response.status_code, 404)

    def test_declined_patient_blocked(self):
        PatientPreference.objects.create(
            patient=self.ana, consent_status=PatientPreference.Consent.DECLINED
        )
        response = self.as_user(self.nurse_a).post(
            self.url, {"body": "Hi"}, format="json"
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Notification.objects.count(), 0)

    def test_unlinked_sender_blocked(self):
        message = self.receive("+639175550000", "Who?", event_id="e9")
        InboundMessage.objects.filter(pk=message.pk).update(health_center=self.center_a)
        message.conversation.health_center = self.center_a
        message.conversation.assigned_to = self.nurse_a
        message.conversation.save(update_fields=["health_center", "assigned_to"])
        url = reverse("notifications:inbox-reply", args=[message.pk])
        response = self.as_user(self.nurse_a).post(url, {"body": "Hi"}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_empty_and_long_blocked(self):
        for body in ("   ", "x" * 321):
            response = self.as_user(self.nurse_a).post(
                self.url, {"body": body}, format="json"
            )
            self.assertEqual(response.status_code, 400)
        self.assertEqual(Notification.objects.count(), 0)

    def test_detail_reports_can_reply(self):
        detail = reverse("notifications:inbox-detail", args=[self.message.pk])
        self.assertTrue(self.as_user(self.nurse_a).get(detail).data["can_reply"])
        PatientPreference.objects.create(
            patient=self.ana, consent_status=PatientPreference.Consent.DECLINED
        )
        self.assertFalse(self.as_user(self.nurse_a).get(detail).data["can_reply"])

    def test_reply_ignores_send_window(self):
        self.as_user(self.nurse_a).post(self.url, {"body": "Hi"}, format="json")
        row = Notification.objects.get()
        night = datetime(2026, 12, 7, 3, 0, tzinfo=ZoneInfo("Asia/Manila"))
        self.assertIsNone(_window_reopens_at(row, night))
        row.kind = MessageTemplate.Kind.BOOKING_NOTICE
        self.assertIsNotNone(_window_reopens_at(row, night))
