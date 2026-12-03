from collections.abc import Callable
from datetime import date, datetime, timedelta

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from apps.accounts.models import User
from apps.appointments.models import Appointment, AppointmentType
from apps.appointments.services import (
    change_status,
    create_appointment,
    create_appointment_type,
    reschedule_appointment,
    update_appointment,
    update_appointment_type,
)
from apps.health_centers.models import HealthCenter
from apps.patients.models import Patient
from apps.patients.services import create_patient

Status = Appointment.Status


def future(days: int = 7) -> datetime:
    return timezone.now() + timedelta(days=days)


def past(days: int = 1) -> datetime:
    return timezone.now() - timedelta(days=days)


class AppointmentServiceTestCase(TestCase):
    @classmethod
    def setUpTestData(cls) -> None:
        cls.center_a = HealthCenter.objects.create(
            name="Center A",
            barangay="Barangay A",
            municipality="City A",
            province="Province A",
        )
        cls.center_b = HealthCenter.objects.create(
            name="Center B",
            barangay="Barangay B",
            municipality="City B",
            province="Province B",
        )
        cls.nurse_a = cls.create_user(
            "nurse.a", User.Role.NURSE_MIDWIFE, cls.center_a
        )
        cls.admin_a = cls.create_user(
            "admin.a", User.Role.HEALTH_CENTER_ADMIN, cls.center_a
        )
        cls.bhw_a = cls.create_user("bhw.a", User.Role.BHW, cls.center_a)
        cls.nurse_b = cls.create_user(
            "nurse.b", User.Role.NURSE_MIDWIFE, cls.center_b
        )
        cls.patient_a = cls.create_patient(cls.center_a, "Maria", "Santos")
        cls.patient_b = cls.create_patient(cls.center_b, "Ana", "Reyes")
        cls.type_a = AppointmentType.objects.create(
            health_center=cls.center_a, name="Prenatal"
        )
        cls.type_a_other = AppointmentType.objects.create(
            health_center=cls.center_a, name="Immunization"
        )
        cls.type_a_inactive = AppointmentType.objects.create(
            health_center=cls.center_a, name="Retired", is_active=False
        )
        cls.type_b = AppointmentType.objects.create(
            health_center=cls.center_b, name="Prenatal"
        )

    @classmethod
    def create_user(
        cls, username: str, role: str, health_center: HealthCenter | None
    ) -> User:
        return User.objects.create_user(
            username=username,
            email=f"{username}@example.com",
            password="Test-Passw0rd!42",
            role=role,
            health_center=health_center,
        )

    @classmethod
    def create_patient(
        cls, center: HealthCenter, first_name: str, last_name: str
    ) -> Patient:
        return create_patient(
            health_center=center,
            first_name=first_name,
            last_name=last_name,
            date_of_birth=date(1990, 1, 1),
            email="patient@example.com",
        )

    def make_appointment(self, **extra) -> Appointment:
        values = {
            "patient": self.patient_a,
            "health_center": self.center_a,
            "appointment_type": self.type_a,
            "scheduled_at": future(),
        }
        values.update(extra)
        return Appointment.objects.create(**values)

    def assert_field_error(
        self, field: str, function: Callable, *args, **kwargs
    ) -> None:
        with self.assertRaises(ValidationError) as context:
            function(*args, **kwargs)
        self.assertIn(field, context.exception.message_dict)


class AppointmentTypeServiceTests(AppointmentServiceTestCase):
    def test_create(self) -> None:
        appointment_type = create_appointment_type(
            health_center=self.center_a,
            name="  Checkup  ",
            duration_minutes=45,
            instructions=" Bring records. ",
        )
        self.assertEqual(appointment_type.name, "Checkup")
        self.assertEqual(appointment_type.duration_minutes, 45)
        self.assertEqual(appointment_type.instructions, "Bring records.")
        self.assertTrue(appointment_type.is_active)

    def test_create_blank_name_rejected(self) -> None:
        self.assert_field_error(
            "name", create_appointment_type, health_center=self.center_a, name="  "
        )

    def test_create_duplicate_name_rejected_case_insensitive(self) -> None:
        self.assert_field_error(
            "name",
            create_appointment_type,
            health_center=self.center_a,
            name="prenatal",
        )

    def test_create_same_name_other_center_allowed(self) -> None:
        appointment_type = create_appointment_type(
            health_center=self.center_b, name="Immunization"
        )
        self.assertEqual(appointment_type.health_center, self.center_b)

    def test_create_zero_duration_rejected(self) -> None:
        self.assert_field_error(
            "duration_minutes",
            create_appointment_type,
            health_center=self.center_a,
            name="Checkup",
            duration_minutes=0,
        )

    def test_update_returns_changed_fields(self) -> None:
        appointment_type, changed = update_appointment_type(
            self.type_a, duration_minutes=60, is_active=False
        )
        self.assertEqual(set(changed), {"duration_minutes", "is_active"})
        appointment_type.refresh_from_db()
        self.assertEqual(appointment_type.duration_minutes, 60)
        self.assertFalse(appointment_type.is_active)

    def test_update_no_change_returns_empty(self) -> None:
        _, changed = update_appointment_type(
            self.type_a, name=self.type_a.name, duration_minutes=30
        )
        self.assertEqual(changed, [])

    def test_update_duplicate_name_rejected(self) -> None:
        self.assert_field_error(
            "name", update_appointment_type, self.type_a, name="immunization"
        )

    def test_update_own_name_case_change_allowed(self) -> None:
        _, changed = update_appointment_type(self.type_a, name="PRENATAL")
        self.assertEqual(changed, ["name"])

    def test_update_invalid_duration_rejected(self) -> None:
        self.assert_field_error(
            "duration_minutes",
            update_appointment_type,
            self.type_a,
            duration_minutes=0,
        )


class CreateAppointmentTests(AppointmentServiceTestCase):
    def test_create(self) -> None:
        appointment = create_appointment(
            patient=self.patient_a,
            appointment_type=self.type_a,
            scheduled_at=future(),
            assigned_staff=self.nurse_a,
            notes="  First visit.  ",
            created_by=self.admin_a,
        )
        self.assertEqual(appointment.status, Status.SCHEDULED)
        self.assertEqual(appointment.health_center, self.center_a)
        self.assertEqual(appointment.assigned_staff, self.nurse_a)
        self.assertEqual(appointment.created_by, self.admin_a)
        self.assertEqual(appointment.notes, "First visit.")
        self.assertIsNone(appointment.rescheduled_from)

    def test_inactive_patient_rejected(self) -> None:
        self.patient_a.is_active = False
        self.patient_a.save(update_fields=["is_active"])
        self.assert_field_error(
            "patient",
            create_appointment,
            patient=self.patient_a,
            appointment_type=self.type_a,
            scheduled_at=future(),
        )

    def test_type_from_other_center_rejected(self) -> None:
        self.assert_field_error(
            "appointment_type",
            create_appointment,
            patient=self.patient_a,
            appointment_type=self.type_b,
            scheduled_at=future(),
        )

    def test_inactive_type_rejected(self) -> None:
        self.assert_field_error(
            "appointment_type",
            create_appointment,
            patient=self.patient_a,
            appointment_type=self.type_a_inactive,
            scheduled_at=future(),
        )

    def test_past_date_rejected(self) -> None:
        self.assert_field_error(
            "scheduled_at",
            create_appointment,
            patient=self.patient_a,
            appointment_type=self.type_a,
            scheduled_at=past(),
        )

    def test_staff_roles_allowed(self) -> None:
        for staff in (self.nurse_a, self.admin_a, None):
            with self.subTest(staff=staff):
                appointment = create_appointment(
                    patient=self.patient_a,
                    appointment_type=self.type_a,
                    scheduled_at=future(),
                    assigned_staff=staff,
                )
                self.assertEqual(appointment.assigned_staff, staff)

    def test_bhw_staff_rejected(self) -> None:
        self.assert_field_error(
            "assigned_staff",
            create_appointment,
            patient=self.patient_a,
            appointment_type=self.type_a,
            scheduled_at=future(),
            assigned_staff=self.bhw_a,
        )

    def test_staff_from_other_center_rejected(self) -> None:
        self.assert_field_error(
            "assigned_staff",
            create_appointment,
            patient=self.patient_a,
            appointment_type=self.type_a,
            scheduled_at=future(),
            assigned_staff=self.nurse_b,
        )

    def test_inactive_staff_rejected(self) -> None:
        self.nurse_a.is_active = False
        self.nurse_a.save(update_fields=["is_active"])
        self.assert_field_error(
            "assigned_staff",
            create_appointment,
            patient=self.patient_a,
            appointment_type=self.type_a,
            scheduled_at=future(),
            assigned_staff=self.nurse_a,
        )

    def test_all_errors_reported_together(self) -> None:
        self.patient_a.is_active = False
        self.patient_a.save(update_fields=["is_active"])
        with self.assertRaises(ValidationError) as context:
            create_appointment(
                patient=self.patient_a,
                appointment_type=self.type_b,
                scheduled_at=past(),
                assigned_staff=self.bhw_a,
            )
        self.assertEqual(
            set(context.exception.message_dict),
            {"patient", "appointment_type", "scheduled_at", "assigned_staff"},
        )
        self.assertEqual(Appointment.objects.count(), 0)


class UpdateAppointmentTests(AppointmentServiceTestCase):
    def test_update_returns_changed_fields(self) -> None:
        appointment = self.make_appointment()
        updated, changed = update_appointment(
            appointment,
            appointment_type=self.type_a_other,
            assigned_staff=self.nurse_a,
            notes="  Bring card.  ",
        )
        self.assertEqual(
            set(changed), {"appointment_type", "assigned_staff", "notes"}
        )
        updated.refresh_from_db()
        self.assertEqual(updated.appointment_type, self.type_a_other)
        self.assertEqual(updated.assigned_staff, self.nurse_a)
        self.assertEqual(updated.notes, "Bring card.")

    def test_no_change_returns_empty(self) -> None:
        appointment = self.make_appointment(notes="Same", assigned_staff=self.nurse_a)
        _, changed = update_appointment(
            appointment,
            appointment_type=self.type_a,
            scheduled_at=appointment.scheduled_at,
            assigned_staff=self.nurse_a,
            notes="Same",
        )
        self.assertEqual(changed, [])

    def test_past_date_allowed_on_edit(self) -> None:
        appointment = self.make_appointment()
        new_time = past()
        updated, changed = update_appointment(appointment, scheduled_at=new_time)
        self.assertEqual(changed, ["scheduled_at"])
        updated.refresh_from_db()
        self.assertEqual(updated.scheduled_at, new_time)

    def test_clear_staff_with_none(self) -> None:
        appointment = self.make_appointment(assigned_staff=self.nurse_a)
        updated, changed = update_appointment(appointment, assigned_staff=None)
        self.assertEqual(changed, ["assigned_staff"])
        updated.refresh_from_db()
        self.assertIsNone(updated.assigned_staff)

    def test_type_from_other_center_rejected(self) -> None:
        appointment = self.make_appointment()
        self.assert_field_error(
            "appointment_type",
            update_appointment,
            appointment,
            appointment_type=self.type_b,
        )
        appointment.refresh_from_db()
        self.assertEqual(appointment.appointment_type, self.type_a)

    def test_inactive_new_type_rejected(self) -> None:
        appointment = self.make_appointment()
        self.assert_field_error(
            "appointment_type",
            update_appointment,
            appointment,
            appointment_type=self.type_a_inactive,
        )

    def test_unchanged_type_may_be_inactive(self) -> None:
        appointment = self.make_appointment()
        AppointmentType.objects.filter(pk=self.type_a.pk).update(is_active=False)
        _, changed = update_appointment(appointment, notes="Still fine.")
        self.assertEqual(changed, ["notes"])

    def test_invalid_staff_rejected_and_nothing_saved(self) -> None:
        appointment = self.make_appointment()
        self.assert_field_error(
            "assigned_staff",
            update_appointment,
            appointment,
            assigned_staff=self.bhw_a,
            notes="Should not save.",
        )
        appointment.refresh_from_db()
        self.assertIsNone(appointment.assigned_staff)
        self.assertEqual(appointment.notes, "")

    def test_closed_appointments_cannot_be_edited(self) -> None:
        for status in (
            Status.COMPLETED,
            Status.MISSED,
            Status.CANCELLED,
            Status.RESCHEDULED,
        ):
            with self.subTest(status=status):
                appointment = self.make_appointment(status=status)
                with self.assertRaises(ValidationError):
                    update_appointment(appointment, notes="Nope.")

    def test_confirmed_can_be_edited(self) -> None:
        appointment = self.make_appointment(status=Status.CONFIRMED)
        _, changed = update_appointment(appointment, notes="Ok.")
        self.assertEqual(changed, ["notes"])


class ChangeStatusTests(AppointmentServiceTestCase):
    def test_allowed_transitions(self) -> None:
        allowed = [
            (Status.SCHEDULED, Status.CONFIRMED),
            (Status.SCHEDULED, Status.COMPLETED),
            (Status.SCHEDULED, Status.MISSED),
            (Status.SCHEDULED, Status.CANCELLED),
            (Status.CONFIRMED, Status.COMPLETED),
            (Status.CONFIRMED, Status.MISSED),
            (Status.CONFIRMED, Status.CANCELLED),
        ]
        for current, target in allowed:
            with self.subTest(current=current, target=target):
                appointment = self.make_appointment(status=current)
                updated = change_status(appointment, status=target)
                self.assertEqual(updated.status, target)
                updated.refresh_from_db()
                self.assertEqual(updated.status, target)

    def test_rejected_transitions(self) -> None:
        rejected = [
            (Status.SCHEDULED, Status.RESCHEDULED),
            (Status.SCHEDULED, Status.SCHEDULED),
            (Status.CONFIRMED, Status.SCHEDULED),
            (Status.CONFIRMED, Status.RESCHEDULED),
            (Status.COMPLETED, Status.CANCELLED),
            (Status.COMPLETED, Status.MISSED),
            (Status.MISSED, Status.CONFIRMED),
            (Status.MISSED, Status.COMPLETED),
            (Status.CANCELLED, Status.SCHEDULED),
            (Status.RESCHEDULED, Status.SCHEDULED),
        ]
        for current, target in rejected:
            with self.subTest(current=current, target=target):
                appointment = self.make_appointment(status=current)
                self.assert_field_error(
                    "status", change_status, appointment, status=target
                )
                appointment.refresh_from_db()
                self.assertEqual(appointment.status, current)

    def test_invalid_status_rejected(self) -> None:
        appointment = self.make_appointment()
        self.assert_field_error(
            "status", change_status, appointment, status="bogus"
        )


class RescheduleAppointmentTests(AppointmentServiceTestCase):
    def test_reschedule(self) -> None:
        old = self.make_appointment(
            assigned_staff=self.nurse_a, notes="Bring card."
        )
        new_time = future(14)
        old_result, new = reschedule_appointment(
            old, scheduled_at=new_time, created_by=self.admin_a
        )
        old_result.refresh_from_db()
        self.assertEqual(old_result.status, Status.RESCHEDULED)
        self.assertEqual(new.status, Status.SCHEDULED)
        self.assertEqual(new.scheduled_at, new_time)
        self.assertEqual(new.rescheduled_from, old_result)
        self.assertEqual(new.patient, self.patient_a)
        self.assertEqual(new.health_center, self.center_a)
        self.assertEqual(new.appointment_type, self.type_a)
        self.assertEqual(new.assigned_staff, self.nurse_a)
        self.assertEqual(new.notes, "Bring card.")
        self.assertEqual(new.created_by, self.admin_a)

    def test_reschedule_from_allowed_statuses(self) -> None:
        for status in (Status.SCHEDULED, Status.CONFIRMED, Status.MISSED):
            with self.subTest(status=status):
                old = self.make_appointment(status=status)
                _, new = reschedule_appointment(old, scheduled_at=future(14))
                self.assertEqual(new.rescheduled_from_id, old.pk)

    def test_reschedule_from_closed_statuses_rejected(self) -> None:
        for status in (Status.COMPLETED, Status.CANCELLED, Status.RESCHEDULED):
            with self.subTest(status=status):
                old = self.make_appointment(status=status)
                with self.assertRaises(ValidationError):
                    reschedule_appointment(old, scheduled_at=future(14))

    def test_cannot_reschedule_twice(self) -> None:
        old = self.make_appointment()
        reschedule_appointment(old, scheduled_at=future(14))
        with self.assertRaises(ValidationError):
            reschedule_appointment(old, scheduled_at=future(21))
        self.assertEqual(Appointment.objects.count(), 2)

    def test_past_date_rejected_and_old_unchanged(self) -> None:
        old = self.make_appointment()
        self.assert_field_error(
            "scheduled_at", reschedule_appointment, old, scheduled_at=past()
        )
        old.refresh_from_db()
        self.assertEqual(old.status, Status.SCHEDULED)
        self.assertEqual(Appointment.objects.count(), 1)

    def test_inactive_patient_rejected(self) -> None:
        old = self.make_appointment()
        self.patient_a.is_active = False
        self.patient_a.save(update_fields=["is_active"])
        self.assert_field_error(
            "patient", reschedule_appointment, old, scheduled_at=future(14)
        )

    def test_inactive_type_rejected(self) -> None:
        old = self.make_appointment()
        AppointmentType.objects.filter(pk=self.type_a.pk).update(is_active=False)
        self.assert_field_error(
            "appointment_type",
            reschedule_appointment,
            old,
            scheduled_at=future(14),
        )

    def test_carried_staff_must_still_be_valid(self) -> None:
        old = self.make_appointment(assigned_staff=self.nurse_a)
        User.objects.filter(pk=self.nurse_a.pk).update(is_active=False)
        self.assert_field_error(
            "assigned_staff",
            reschedule_appointment,
            old,
            scheduled_at=future(14),
        )
        self.assertEqual(Appointment.objects.count(), 1)

    def test_replacement_staff_accepted(self) -> None:
        old = self.make_appointment(assigned_staff=self.nurse_a)
        User.objects.filter(pk=self.nurse_a.pk).update(is_active=False)
        _, new = reschedule_appointment(
            old, scheduled_at=future(14), assigned_staff=self.admin_a
        )
        self.assertEqual(new.assigned_staff, self.admin_a)

    def test_clear_staff_with_none(self) -> None:
        old = self.make_appointment(assigned_staff=self.nurse_a)
        _, new = reschedule_appointment(
            old, scheduled_at=future(14), assigned_staff=None
        )
        self.assertIsNone(new.assigned_staff)
