from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import IntegrityError, connections, transaction
from django.test import TestCase, TransactionTestCase
from django.utils import timezone

from apps.health_centers.models import HealthCenter
from apps.patients.models import Patient
from apps.patients.services import create_patient


def make_center(name: str) -> HealthCenter:
    return HealthCenter.objects.create(
        name=name,
        barangay=f"Barangay {name}",
        municipality=f"City {name}",
        province=f"Province {name}",
    )


class CreatePatientTests(TestCase):
    @classmethod
    def setUpTestData(cls) -> None:
        cls.center_a = make_center("Center A")
        cls.center_b = make_center("Center B")

    def make(self, center: HealthCenter | None = None, **overrides) -> Patient:
        data = {
            "health_center": center or self.center_a,
            "first_name": "Juan",
            "last_name": "Dela Cruz",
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
            self.make(first_name="   ")
        self.assertEqual(self.make().patient_number, "00001")

    def test_first_name_required(self) -> None:
        with self.assertRaises(ValidationError) as ctx:
            self.make(first_name="   ")
        self.assertIn("first_name", ctx.exception.message_dict)

    def test_last_name_required(self) -> None:
        with self.assertRaises(ValidationError) as ctx:
            self.make(last_name="   ")
        self.assertIn("last_name", ctx.exception.message_dict)

    def test_full_name_joins_present_parts(self) -> None:
        patient = self.make(middle_name="Santos", suffix="Jr.")
        self.assertEqual(patient.full_name, "Juan Santos Dela Cruz Jr.")
        self.assertEqual(self.make().full_name, "Juan Dela Cruz")

    def test_optional_fields_are_saved(self) -> None:
        patient = self.make(
            sex="male",
            address_line=" 12 Rizal St ",
            purok_sitio="Purok 3",
            barangay="Barangay A",
            emergency_contact_name="Maria Dela Cruz",
            emergency_contact_phone="09170000000",
        )
        patient.refresh_from_db()
        self.assertEqual(patient.sex, "male")
        self.assertEqual(patient.address_line, "12 Rizal St")
        self.assertEqual(patient.purok_sitio, "Purok 3")
        self.assertEqual(patient.emergency_contact_name, "Maria Dela Cruz")

    def test_invalid_sex_rejected(self) -> None:
        with self.assertRaises(ValidationError) as ctx:
            self.make(sex="unknown")
        self.assertIn("sex", ctx.exception.message_dict)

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
                first_name="No",
                last_name="Contact",
                date_of_birth=timezone.localdate(),
            )


class ConcurrentCreatePatientTests(TransactionTestCase):
    def test_parallel_creates_get_unique_sequential_numbers(self) -> None:
        center = make_center("Center C")
        workers = 8

        def register(index: int) -> int:
            try:
                patient = create_patient(
                    health_center=center,
                    first_name="Parallel",
                    last_name=str(index),
                    date_of_birth=timezone.localdate() - timedelta(days=365 * 20),
                    contact_number="09171234567",
                )
                return patient.number
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=workers) as pool:
            numbers = list(pool.map(register, range(workers)))

        self.assertEqual(sorted(numbers), list(range(1, workers + 1)))
        self.assertEqual(
            Patient.objects.filter(health_center=center).count(), workers
        )
