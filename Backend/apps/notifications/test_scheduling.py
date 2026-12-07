from datetime import date, timedelta

from django.test import TestCase
from django.utils import timezone

from apps.appointments.models import Appointment, AppointmentType
from apps.appointments.services import (
    change_status,
    create_appointment,
    reschedule_appointment,
    update_appointment,
)
from apps.health_centers.models import HealthCenter
from apps.notifications.models import Notification
from apps.notifications.queue import process
from apps.notifications.scheduling import schedule_reminders
from apps.patients.models import Patient, PatientPreference


class SchedulingTests(TestCase):
    def setUp(self):
        self.center = HealthCenter.objects.create(
            name="Center", barangay="B", municipality="M", province="P"
        )
        self.patient = Patient.objects.create(
            health_center=self.center,
            number=1,
            first_name="Ana",
            last_name="Cruz",
            date_of_birth=date(1990, 1, 1),
            contact_number="09171234567",
        )
        self.preference = PatientPreference.objects.create(
            patient=self.patient, consent_status=PatientPreference.Consent.GRANTED
        )
        self.type = AppointmentType.objects.create(
            health_center=self.center, name="Checkup"
        )
        self.when = timezone.now() + timedelta(days=10)

    def book(self, when=None) -> Appointment:
        return create_appointment(
            patient=self.patient,
            appointment_type=self.type,
            scheduled_at=when or self.when,
        )

    def kinds(self, status="queued") -> list[str]:
        return sorted(
            Notification.objects.filter(status=status).values_list("kind", flat=True)
        )

    def test_booking_queues_notice(self):
        self.book()
        self.assertEqual(self.kinds(), ["booking_notice"])
        self.assertIn("Ana", Notification.objects.get().body)

    def test_no_consent_queues_nothing(self):
        self.preference.consent_status = PatientPreference.Consent.PENDING
        self.preference.save()
        self.book()
        self.assertEqual(schedule_reminders(now=self.when - timedelta(hours=1)), 0)
        self.assertFalse(Notification.objects.exists())

    def test_reminders_queue_once_each(self):
        self.book()
        for hours, expected in ((72, 0), (47, 1), (46, 0), (23, 1), (22, 0)):
            now = self.when - timedelta(hours=hours)
            self.assertEqual(schedule_reminders(now=now), expected, hours)
        self.assertEqual(
            self.kinds(), ["booking_notice", "first_reminder", "second_reminder"]
        )

    def test_late_booking_skips_passed_reminders(self):
        self.book(timezone.now() + timedelta(hours=12))
        self.assertEqual(schedule_reminders(), 0)

    def test_cancel_cancels_queued(self):
        change_status(self.book(), status=Appointment.Status.CANCELLED)
        self.assertEqual(self.kinds(), [])

    def test_reschedule_replaces_notice(self):
        reschedule_appointment(self.book(), scheduled_at=self.when + timedelta(days=1))
        self.assertEqual(self.kinds(), ["booking_notice"])
        self.assertEqual(self.kinds("cancelled"), ["booking_notice"])

    def test_time_edit_and_back_notifies_again(self):
        appointment = self.book()
        for when in (self.when + timedelta(days=1), self.when):
            update_appointment(appointment, scheduled_at=when)
        self.assertEqual(self.kinds(), ["booking_notice"])
        self.assertEqual(len(self.kinds("cancelled")), 2)

    def test_withdrawn_consent_cancels_at_send_time(self):
        self.book()
        self.preference.consent_status = PatientPreference.Consent.DECLINED
        self.preference.save()
        row = process(Notification.objects.get())
        self.assertEqual(row.status, Notification.Status.CANCELLED)
