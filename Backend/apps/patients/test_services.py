from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from apps.health_centers.models import HealthCenter
from apps.patients.models import Patient
from apps.patients.services import create_patient


class CreatePatientTests(TestCase):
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

    def make(self, center: HealthCenter | None = None, **overrides) -> Patient:
        data = {
            "health_center": center or self.center_a,
            "full_name": "Juan Dela Cruz",
            "date_of_birth": timezone.localdate() - timedelta(days=365 * 30),
            "contact_number": "09171234567",
        }
        data.update(overrides)
        return create_patient(**data)

    def test_numbers_are_sequential_and_padded(self) -> None:
        first = self.make()
        second = self.make()
        third = self.make()
        self.assertEqual(
            [first.patient_number, second.patient_number, third.patient_number],
            ["00001", "00002", "00003"],
        )

    def test_numbers_are_independent_per_center(self) -> None:
        self.make(self.center_a)
        self.make(self.center_a)
        first_b = self.make(self.center_b)
        self.assertEqual(first_b.patient_number, "00001")

    def test_number_never_reused_after_deactivation(self) -> None:
        first = self.make()
        first.is_active = False
        first.save(update_fields=["is_active"])
        self.assertEqual(self.make().patient_number, "00002")

    def test_failed_create_does_not_consume_number(self) -> None:
        with self.assertRaises(ValidationError):
            self.make(full_name="   ")
        self.assertEqual(self.make().patient_number, "00001")

    def test_full_name_required(self) -> None:
        with self.assertRaises(ValidationError) as ctx:
            self.make(full_name="   ")
        self.assertIn("full_name", ctx.exception.message_dict)

    def test_future_birth_date_rejected(self) -> None:
        with self.assertRaises(ValidationError) as ctx:
            self.make(date_of_birth=timezone.localdate() + timedelta(days=1))
        self.assertIn("date_of_birth", ctx.exception.message_dict)

    def test_contact_number_only_ok(self) -> None:
        patient = self.make(contact_number="09171234567", email="")
        self.assertEqual(patient.email, "")

    def test_email_only_ok(self) -> None:
        patient = self.make(contact_number="", email="Juan@Example.com")
        self.assertEqual(patient.email, "juan@example.com")

    def test_no_contact_rejected(self) -> None:
        with self.assertRaises(ValidationError) as ctx:
            self.make(contact_number="  ", email="")
        self.assertEqual(
            set(ctx.exception.message_dict), {"contact_number", "email"}
        )

    def test_invalid_email_rejected(self) -> None:
        with self.assertRaises(ValidationError) as ctx:
            self.make(contact_number="", email="not-an-email")
        self.assertIn("email", ctx.exception.message_dict)

    def test_db_constraint_blocks_no_contact(self) -> None:
        with self.assertRaises(IntegrityError), transaction.atomic():
            Patient.objects.create(
                health_center=self.center_a,
                number=1,
                full_name="No Contact",
                date_of_birth=timezone.localdate(),
            )