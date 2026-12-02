from datetime import date

from django.contrib.auth.models import AnonymousUser
from django.test import TestCase

from apps.accounts.models import User
from apps.health_centers.models import HealthCenter
from apps.patients.models import Patient
from apps.patients.selectors import patient_list
from apps.patients.services import create_patient


class PatientListTests(TestCase):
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
        cls.sysadmin = cls.create_user("sysadmin", User.Role.SYSTEM_ADMIN, None)
        cls.nurse_a = cls.create_user(
            "nurse.a", User.Role.NURSE_MIDWIFE, cls.center_a
        )
        cls.bhw_b = cls.create_user("bhw.b", User.Role.BHW, cls.center_b)
        cls.patient_a1 = cls.create_patient(cls.center_a, "Patient", "A1")
        cls.patient_a2 = cls.create_patient(cls.center_a, "Patient", "A2")
        cls.patient_b1 = cls.create_patient(cls.center_b, "Patient", "B1")
        cls.patient_b2 = cls.create_patient(cls.center_b, "Patient", "B2")
        # BHW only sees patients assigned to them. b2 stays unassigned.
        Patient.objects.filter(pk=cls.patient_b1.pk).update(assigned_bhw=cls.bhw_b)
        cls.patient_b1.refresh_from_db()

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
    def create_patient(cls, center: HealthCenter, first_name: str, last_name: str):
        return create_patient(
            health_center=center,
            first_name=first_name,
            last_name=last_name,
            date_of_birth=date(1990, 1, 1),
            email="patient@example.com",
        )

    def test_center_user_sees_own_center_only(self) -> None:
        self.assertEqual(
            set(patient_list(self.nurse_a)), {self.patient_a1, self.patient_a2}
        )

    def test_bhw_sees_assigned_patients_only(self) -> None:
        self.assertEqual(set(patient_list(self.bhw_b)), {self.patient_b1})

    def test_system_admin_sees_all(self) -> None:
        self.assertEqual(
            set(patient_list(self.sysadmin)),
            {self.patient_a1, self.patient_a2, self.patient_b1, self.patient_b2},
        )

    def test_anonymous_sees_nothing(self) -> None:
        self.assertFalse(patient_list(AnonymousUser()).exists())

    def test_inactive_hidden_by_default(self) -> None:
        self.patient_a1.is_active = False
        self.patient_a1.save(update_fields=["is_active"])
        self.assertEqual(set(patient_list(self.nurse_a)), {self.patient_a2})
        self.assertEqual(
            set(patient_list(self.nurse_a, include_inactive=True)),
            {self.patient_a1, self.patient_a2},
        )