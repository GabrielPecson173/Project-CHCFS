from datetime import date, datetime, timedelta
from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from apps.health_centers.models import HealthCenter
from apps.notifications import queue
from apps.notifications.management.commands.run_notification_worker import Command
from apps.notifications.models import Notification
from apps.notifications.providers import (
    InvalidRecipient,
    ProviderError,
    SendResult,
)
from apps.patients.models import Patient

Status = Notification.Status
SMS_RESULT = SendResult(provider="smsgate", provider_message_id="prov-1")
EMAIL_RESULT = SendResult(provider="brevo", provider_message_id="<brevo-1>")


def local(hour: int, minute: int = 0, day: int = 7) -> datetime:
    return timezone.make_aware(datetime(2026, 12, day, hour, minute))


class QueueTestCase(TestCase):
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

    def make(self, **overrides) -> Notification:
        values = {
            "health_center": self.center,
            "patient": self.patient,
            "kind": "booking_notice",
            "channel": "sms",
            "recipient": "09171234567",
            "body": "Hello",
            "send_at": local(0),
        }
        row, _ = queue.enqueue(**{**values, **overrides})
        return row


class EnqueueTests(QueueTestCase):
    def test_creates_queued_row(self):
        row = self.make()
        self.assertEqual(row.status, Status.QUEUED)
        self.assertEqual(row.attempts, 0)
        self.assertTrue(row.reference.startswith("chcfs-"))

    def test_sms_drops_subject(self):
        self.assertEqual(self.make(subject="ignored").subject, "")

    def test_same_dedupe_key_returns_existing(self):
        first, created_first = queue.enqueue(
            health_center=self.center,
            patient=self.patient,
            kind="booking_notice",
            channel="sms",
            recipient="09171234567",
            body="Hello",
            dedupe_key="appt-1:booking_notice:sms",
        )
        second, created_second = queue.enqueue(
            health_center=self.center,
            patient=self.patient,
            kind="booking_notice",
            channel="sms",
            recipient="09171234567",
            body="Other",
            dedupe_key="appt-1:booking_notice:sms",
        )
        self.assertTrue(created_first)
        self.assertFalse(created_second)
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(Notification.objects.count(), 1)

    def test_no_dedupe_key_allows_duplicates(self):
        self.make()
        self.make()
        self.assertEqual(Notification.objects.count(), 2)

    def test_references_are_unique(self):
        self.assertNotEqual(self.make().reference, self.make().reference)


class ClaimTests(QueueTestCase):
    def test_claims_only_due_queued_rows(self):
        now = local(10)
        due = self.make(send_at=now - timedelta(minutes=1))
        self.make(send_at=now + timedelta(hours=1))
        sent = self.make(send_at=now - timedelta(minutes=1))
        Notification.objects.filter(pk=sent.pk).update(status=Status.SENT)

        claimed = queue.claim_due(limit=10, now=now)

        self.assertEqual([row.pk for row in claimed], [due.pk])
        due.refresh_from_db()
        self.assertEqual(due.status, Status.SENDING)
        self.assertEqual(due.locked_at, now)

    def test_claimed_rows_are_not_claimed_twice(self):
        now = local(10)
        self.make(send_at=now)
        self.assertEqual(len(queue.claim_due(limit=10, now=now)), 1)
        self.assertEqual(queue.claim_due(limit=10, now=now), [])

    def test_limit(self):
        now = local(10)
        for _ in range(3):
            self.make(send_at=now)
        self.assertEqual(len(queue.claim_due(limit=2, now=now)), 2)

    def test_stale_sending_row_fails_without_resend(self):
        now = local(10)
        row = self.make()
        Notification.objects.filter(pk=row.pk).update(
            status=Status.SENDING, locked_at=now - queue.STALE_AFTER - timedelta(seconds=1)
        )
        self.assertEqual(queue.recover_stale(now=now), 1)
        row.refresh_from_db()
        self.assertEqual(row.status, Status.FAILED)
        self.assertEqual(row.last_error, queue.STALE_ERROR)

    def test_fresh_sending_row_untouched(self):
        now = local(10)
        row = self.make()
        Notification.objects.filter(pk=row.pk).update(
            status=Status.SENDING, locked_at=now - timedelta(minutes=1)
        )
        self.assertEqual(queue.recover_stale(now=now), 0)


class ProcessTests(QueueTestCase):
    def process(self, row: Notification, now: datetime | None = None) -> Notification:
        (claimed,) = queue.claim_due(limit=1, now=local(10))
        return queue.process(claimed, now=now or local(10))

    def test_sms_success(self):
        row = self.make()
        with patch.object(queue, "send_sms", return_value=SMS_RESULT) as send:
            result = self.process(row)
        send.assert_called_once_with(
            to="09171234567", body="Hello", reference=row.reference
        )
        row.refresh_from_db()
        self.assertEqual(result.status, Status.SENT)
        self.assertEqual(row.status, Status.SENT)
        self.assertEqual(row.attempts, 1)
        self.assertEqual(row.provider, "smsgate")
        self.assertEqual(row.provider_message_id, "prov-1")
        self.assertEqual(row.sent_at, local(10))
        self.assertIsNone(row.locked_at)

    def test_email_success(self):
        row = self.make(
            channel="email",
            recipient="ana@example.com",
            recipient_name="Ana Cruz",
            subject="Hi",
        )
        with patch.object(queue, "send_email", return_value=EMAIL_RESULT) as send:
            self.process(row)
        send.assert_called_once_with(
            to="ana@example.com",
            to_name="Ana Cruz",
            subject="Hi",
            body="Hello",
            reference=row.reference,
        )
        row.refresh_from_db()
        self.assertEqual(row.status, Status.SENT)
        self.assertEqual(row.provider_message_id, "<brevo-1>")

    def test_retryable_error_requeues_with_backoff(self):
        row = self.make()
        error = ProviderError("timeout", retryable=True)
        with patch.object(queue, "send_sms", side_effect=error):
            self.process(row)
        row.refresh_from_db()
        self.assertEqual(row.status, Status.QUEUED)
        self.assertEqual(row.attempts, 1)
        self.assertEqual(row.next_attempt_at, local(10) + queue.RETRY_DELAYS[0])
        self.assertEqual(row.last_error, "timeout")

    def test_backoff_grows(self):
        row = self.make()
        error = ProviderError("timeout", retryable=True)
        for attempt in range(1, queue.MAX_ATTEMPTS):
            Notification.objects.filter(pk=row.pk).update(
                next_attempt_at=local(10), status=Status.QUEUED
            )
            with patch.object(queue, "send_sms", side_effect=error):
                self.process(row)
            row.refresh_from_db()
            self.assertEqual(row.attempts, attempt)
            self.assertEqual(row.status, Status.QUEUED)
            self.assertEqual(
                row.next_attempt_at, local(10) + queue.RETRY_DELAYS[attempt - 1]
            )

    def test_retryable_error_fails_after_max_attempts(self):
        row = self.make()
        Notification.objects.filter(pk=row.pk).update(attempts=queue.MAX_ATTEMPTS - 1)
        error = ProviderError("HTTP 503", retryable=True)
        with patch.object(queue, "send_sms", side_effect=error):
            self.process(row)
        row.refresh_from_db()
        self.assertEqual(row.status, Status.FAILED)
        self.assertEqual(row.attempts, queue.MAX_ATTEMPTS)
        self.assertEqual(row.failed_at, local(10))

    def test_permanent_error_fails_at_once(self):
        row = self.make()
        with patch.object(queue, "send_sms", side_effect=InvalidRecipient("bad number")):
            self.process(row)
        row.refresh_from_db()
        self.assertEqual(row.status, Status.FAILED)
        self.assertEqual(row.attempts, 1)
        self.assertEqual(row.last_error, "bad number")

    def test_unexpected_error_fails_row_and_keeps_going(self):
        row = self.make()
        with (
            patch.object(queue, "send_sms", side_effect=RuntimeError("boom")),
            self.assertLogs(queue.logger, level="ERROR"),
        ):
            self.process(row)
        row.refresh_from_db()
        self.assertEqual(row.status, Status.FAILED)
        self.assertEqual(row.last_error, "Unexpected error: RuntimeError.")

    def test_before_window_waits_until_it_opens(self):
        row = self.make()
        (claimed,) = queue.claim_due(limit=1, now=local(6))
        with patch.object(queue, "send_sms") as send:
            queue.process(claimed, now=local(6))
        send.assert_not_called()
        row.refresh_from_db()
        self.assertEqual(row.status, Status.QUEUED)
        self.assertEqual(row.attempts, 0)
        self.assertEqual(row.next_attempt_at, local(8))

    def test_after_window_waits_until_next_day(self):
        row = self.make()
        (claimed,) = queue.claim_due(limit=1, now=local(21))
        with patch.object(queue, "send_sms") as send:
            queue.process(claimed, now=local(21))
        send.assert_not_called()
        row.refresh_from_db()
        self.assertEqual(row.status, Status.QUEUED)
        self.assertEqual(row.attempts, 0)
        self.assertEqual(row.next_attempt_at, local(8, day=8))

    def test_window_end_is_exclusive(self):
        row = self.make()
        (claimed,) = queue.claim_due(limit=1, now=local(20))
        with patch.object(queue, "send_sms") as send:
            queue.process(claimed, now=local(20))
        send.assert_not_called()
        row.refresh_from_db()
        self.assertEqual(row.next_attempt_at, local(8, day=8))


class RunOnceTests(QueueTestCase):
    def test_counts_outcomes(self):
        self.make()
        self.make(recipient="bad")
        results = [SMS_RESULT, InvalidRecipient("bad number")]

        def fake_send(**_):
            result = results.pop(0)
            if isinstance(result, Exception):
                raise result
            return result

        with patch.object(queue, "send_sms", side_effect=fake_send):
            outcome = queue.run_once(batch_size=10, now=local(10))

        self.assertEqual(dict(outcome), {Status.SENT: 1, Status.FAILED: 1})

    def test_empty_queue(self):
        self.assertEqual(queue.run_once(now=local(10)), {})

    def test_command_once(self):
        self.make()
        out = StringIO()
        with (
            patch.object(queue, "send_sms", return_value=SMS_RESULT),
            patch.object(queue.timezone, "now", return_value=local(10)),
        ):
            call_command(Command(), "--once", stdout=out)
        self.assertIn("1 sent", out.getvalue())
        self.assertEqual(Notification.objects.get().status, Status.SENT)


class CancelTests(QueueTestCase):
    def test_cancels_only_queued(self):
        from apps.appointments.models import Appointment, AppointmentType

        kind = AppointmentType.objects.create(health_center=self.center, name="Checkup")
        appointment = Appointment.objects.create(
            patient=self.patient,
            health_center=self.center,
            appointment_type=kind,
            scheduled_at=local(9, day=10),
        )
        queued = self.make(appointment=appointment)
        sent = self.make(appointment=appointment, kind="first_reminder")
        Notification.objects.filter(pk=sent.pk).update(status=Status.SENT)

        self.assertEqual(queue.cancel_queued(appointment=appointment), 1)
        queued.refresh_from_db()
        sent.refresh_from_db()
        self.assertEqual(queued.status, Status.CANCELLED)
        self.assertEqual(sent.status, Status.SENT)


class DeliveryReportTests(QueueTestCase):
    def sent_row(self) -> Notification:
        row = self.make()
        Notification.objects.filter(pk=row.pk).update(
            status=Status.SENT, provider="smsgate", provider_message_id="prov-1"
        )
        return row

    def test_delivered(self):
        row = self.sent_row()
        result = queue.apply_delivery_report(
            provider_message_id="prov-1", delivered=True, at=local(11)
        )
        row.refresh_from_db()
        self.assertEqual(result.pk, row.pk)
        self.assertEqual(row.status, Status.DELIVERED)
        self.assertEqual(row.delivered_at, local(11))

    def test_matches_our_reference(self):
        row = self.sent_row()
        queue.apply_delivery_report(
            provider_message_id=row.reference, delivered=True, at=local(11)
        )
        row.refresh_from_db()
        self.assertEqual(row.status, Status.DELIVERED)

    def test_failed_report(self):
        row = self.sent_row()
        queue.apply_delivery_report(
            provider_message_id="prov-1", delivered=False, at=local(11), error="Handset off"
        )
        row.refresh_from_db()
        self.assertEqual(row.status, Status.FAILED)
        self.assertEqual(row.failed_at, local(11))
        self.assertEqual(row.last_error, "Handset off")

    def test_delivered_is_final(self):
        row = self.sent_row()
        queue.apply_delivery_report(
            provider_message_id="prov-1", delivered=True, at=local(11)
        )
        queue.apply_delivery_report(
            provider_message_id="prov-1", delivered=False, at=local(12), error="late"
        )
        row.refresh_from_db()
        self.assertEqual(row.status, Status.DELIVERED)
        self.assertEqual(row.last_error, "")

    def test_unknown_id(self):
        self.assertIsNone(
            queue.apply_delivery_report(provider_message_id="nope", delivered=True)
        )
