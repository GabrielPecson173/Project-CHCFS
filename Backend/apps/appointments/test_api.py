from datetime import timedelta

from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import User
from apps.appointments.models import Appointment, AppointmentType
from apps.appointments.services import create_appointment
from apps.audit.models import AuditLog
from apps.health_centers.models import HealthCenter
from apps.patients.models import Patient
from apps.patients.services import create_patient

Status = Appointment.Status


class AppointmentApiTestCase(APITestCase):
    @classmethod
    def setUpTestData(cls) -> None:
        cls.center_a = cls.create_center("A")
        cls.center_b = cls.create_center("B")
        cls.sysadmin = cls.create_user("sysadmin", User.Role.SYSTEM_ADMIN, None)
        cls.admin_a = cls.create_user(
            "admin.a", User.Role.HEALTH_CENTER_ADMIN, cls.center_a
        )
        cls.nurse_a = cls.create_user(
            "nurse.a", User.Role.NURSE_MIDWIFE, cls.center_a
        )
        cls.bhw_a = cls.create_user("bhw.a", User.Role.BHW, cls.center_a)
        cls.nurse_b = cls.create_user(
            "nurse.b", User.Role.NURSE_MIDWIFE, cls.center_b
        )
        cls.patient_a = cls.create_patient(cls.center_a, "Maria")
        cls.patient_unassigned = cls.create_patient(cls.center_a, "Juana")
        cls.patient_b = cls.create_patient(cls.center_b, "Ana")
        Patient.objects.filter(pk=cls.patient_a.pk).update(assigned_bhw=cls.bhw_a)
        cls.type_a = AppointmentType.objects.create(
            health_center=cls.center_a, name="Prenatal", instructions="Bring records."
        )
        cls.type_b = AppointmentType.objects.create(
            health_center=cls.center_b, name="Prenatal"
        )
        cls.appointment_a = cls.book(cls.patient_a, cls.type_a)
        cls.appointment_unassigned = cls.book(cls.patient_unassigned, cls.type_a)
        cls.appointment_b = cls.book(cls.patient_b, cls.type_b)

    @staticmethod
    def create_center(letter: str) -> HealthCenter:
        return HealthCenter.objects.create(
            name=f"Center {letter}",
            barangay=f"Barangay {letter}",
            municipality=f"City {letter}",
            province=f"Province {letter}",
        )

    @staticmethod
    def create_user(
        username: str, role: str, health_center: HealthCenter | None
    ) -> User:
        return User.objects.create_user(
            username=username,
            email=f"{username}@example.com",
            password="Test-Passw0rd!42",
            role=role,
            health_center=health_center,
        )

    @staticmethod
    def create_patient(center: HealthCenter, first_name: str) -> Patient:
        return create_patient(
            health_center=center,
            first_name=first_name,
            last_name="Santos",
            date_of_birth=timezone.localdate() - timedelta(days=9000),
            contact_number="09170000000",
        )

    @staticmethod
    def book(patient: Patient, appointment_type: AppointmentType) -> Appointment:
        return create_appointment(
            patient=patient,
            appointment_type=appointment_type,
            scheduled_at=timezone.now() + timedelta(days=7),
        )

    def login(self, user: User) -> APIClient:
        self.client.force_authenticate(user=user)
        return self.client

    def payload(self, **overrides) -> dict:
        return {
            "patient": self.patient_a.pk,
            "appointment_type": self.type_a.pk,
            "scheduled_at": (timezone.now() + timedelta(days=3)).isoformat(),
        } | overrides

    @staticmethod
    def url(name: str, *args: int) -> str:
        return reverse(f"appointments:{name}", args=args)

    def result_ids(self, **params) -> set[int]:
        response = self.client.get(self.url("list"), params)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        return {row["id"] for row in response.data["results"]}

    def assert_audit(self, action: str, target, fields: list[str]) -> None:
        log = AuditLog.objects.get(
            action=action,
            target_type=target._meta.label,
            target_id=str(target.pk),
        )
        self.assertEqual(log.changed_fields, fields)


class AppointmentReadApiTests(AppointmentApiTestCase):
    def test_anonymous_denied(self) -> None:
        response = self.client.get(self.url("list"))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_staff_list_own_center(self) -> None:
        for user in (self.admin_a, self.nurse_a):
            with self.subTest(user=user.username):
                self.login(user)
                self.assertEqual(
                    self.result_ids(),
                    {self.appointment_a.pk, self.appointment_unassigned.pk},
                )

    def test_bhw_lists_assigned_patients_only(self) -> None:
        self.login(self.bhw_a)
        self.assertEqual(self.result_ids(), {self.appointment_a.pk})

    def test_system_admin_lists_all(self) -> None:
        self.login(self.sysadmin)
        self.assertEqual(len(self.result_ids()), 3)

    def test_filter_by_patient(self) -> None:
        self.login(self.nurse_a)
        self.assertEqual(
            self.result_ids(patient=self.patient_a.pk), {self.appointment_a.pk}
        )

    def test_multi_value_filters(self) -> None:
        self.login(self.nurse_a)
        both = {self.appointment_a.pk, self.appointment_unassigned.pk}
        self.assertEqual(self.result_ids(status="scheduled,confirmed"), both)
        self.assertEqual(self.result_ids(appointment_type=str(self.type_a.pk)), both)
        self.assertEqual(self.result_ids(status="cancelled"), set())

    def test_ordering(self) -> None:
        Appointment.objects.filter(pk=self.appointment_a.pk).update(
            scheduled_at=timezone.now() + timedelta(days=30)
        )
        self.login(self.nurse_a)
        later, sooner = self.appointment_a.pk, self.appointment_unassigned.pk
        cases = {
            "": [later, sooner],
            "scheduled_at": [sooner, later],
            # Juana before Maria.
            "patient": [sooner, later],
            "-patient": [later, sooner],
        }
        for ordering, expected in cases.items():
            with self.subTest(ordering=ordering):
                params = {"ordering": ordering} if ordering else {}
                response = self.client.get(self.url("list"), params)
                self.assertEqual(
                    [row["id"] for row in response.data["results"]], expected
                )

    def test_invalid_filters_rejected(self) -> None:
        self.login(self.nurse_a)
        for params in (
            {"status": "bogus"},
            {"appointment_type": "x"},
            {"ordering": "notes"},
            {"date_from": "bad"},
            {"date_from": "2030-02-01", "date_to": "2030-01-01"},
        ):
            with self.subTest(params=params):
                response = self.client.get(self.url("list"), params)
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_retrieve_shows_instructions_and_audits(self) -> None:
        response = self.login(self.nurse_a).get(
            self.url("detail", self.appointment_a.pk)
        )
        self.assertEqual(
            response.data["appointment_type"]["instructions"], "Bring records."
        )
        self.assert_audit(AuditLog.Action.READ, self.appointment_a, [])

    def test_other_center_is_not_found(self) -> None:
        response = self.login(self.nurse_a).get(
            self.url("detail", self.appointment_b.pk)
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


class AppointmentWriteApiTests(AppointmentApiTestCase):
    def test_create(self) -> None:
        response = self.login(self.nurse_a).post(self.url("list"), self.payload())
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        appointment = Appointment.objects.get(pk=response.data["id"])
        self.assertEqual(appointment.created_by, self.nurse_a)
        self.assert_audit(
            AuditLog.Action.CREATE,
            appointment,
            ["appointment_type", "patient", "scheduled_at"],
        )

    def test_create_rejects_invalid_input(self) -> None:
        self.login(self.nurse_a)
        cases = {
            "patient": self.patient_b.pk,
            "appointment_type": self.type_b.pk,
            "assigned_staff": self.bhw_a.pk,
            "scheduled_at": (timezone.now() - timedelta(days=1)).isoformat(),
        }
        for field, value in cases.items():
            with self.subTest(field=field):
                response = self.client.post(
                    self.url("list"), self.payload(**{field: value})
                )
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertIn(field, response.data)

    def test_bhw_cannot_write(self) -> None:
        self.login(self.bhw_a)
        pk = self.appointment_a.pk
        responses = [
            self.client.post(self.url("list"), self.payload()),
            self.client.patch(self.url("detail", pk), {"notes": "x"}),
            self.client.post(self.url("status", pk), {"status": "confirmed"}),
            self.client.post(self.url("reschedule", pk), {}),
        ]
        for response in responses:
            self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_update(self) -> None:
        response = self.login(self.nurse_a).patch(
            self.url("detail", self.appointment_a.pk), {"notes": "Fasting"}
        )
        self.assertEqual(response.data["notes"], "Fasting")
        self.assert_audit(AuditLog.Action.UPDATE, self.appointment_a, ["notes"])

    def test_status_change(self) -> None:
        response = self.login(self.nurse_a).post(
            self.url("status", self.appointment_a.pk), {"status": "confirmed"}
        )
        self.assertEqual(response.data["status"], Status.CONFIRMED)
        self.assert_audit(AuditLog.Action.UPDATE, self.appointment_a, ["status"])

    def test_invalid_status_change(self) -> None:
        response = self.login(self.nurse_a).post(
            self.url("status", self.appointment_a.pk), {"status": "rescheduled"}
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(AuditLog.objects.exists())

    def test_reschedule(self) -> None:
        response = self.login(self.nurse_a).post(
            self.url("reschedule", self.appointment_a.pk),
            {"scheduled_at": (timezone.now() + timedelta(days=14)).isoformat()},
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(response.data["rescheduled_from"], self.appointment_a.pk)
        self.appointment_a.refresh_from_db()
        self.assertEqual(self.appointment_a.status, Status.RESCHEDULED)
        self.assert_audit(AuditLog.Action.UPDATE, self.appointment_a, ["status"])
        new = Appointment.objects.get(pk=response.data["id"])
        self.assert_audit(AuditLog.Action.CREATE, new, ["scheduled_at"])
        self.assertEqual(new.status, Status.SCHEDULED)
        self.assertEqual(
            self.result_ids(),
            {self.appointment_a.pk, new.pk, self.appointment_unassigned.pk},
        )
        self.assertEqual(
            self.result_ids(status=Status.RESCHEDULED), {self.appointment_a.pk}
        )


class AppointmentTypeApiTests(AppointmentApiTestCase):
    def test_list_own_center(self) -> None:
        response = self.login(self.bhw_a).get(self.url("type-list"))
        self.assertEqual(
            [row["id"] for row in response.data["results"]], [self.type_a.pk]
        )

    def test_create(self) -> None:
        response = self.login(self.admin_a).post(
            self.url("type-list"), {"name": "Dental"}
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(response.data["health_center"]["id"], self.center_a.pk)

    def test_duplicate_name_rejected(self) -> None:
        response = self.login(self.admin_a).post(
            self.url("type-list"), {"name": "prenatal"}
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("name", response.data)

    def test_deactivate_hides_from_default_list(self) -> None:
        self.login(self.admin_a)
        self.client.patch(
            self.url("type-detail", self.type_a.pk), {"is_active": False}, format="json"
        )
        response = self.client.get(self.url("type-list"))
        self.assertEqual(response.data["results"], [])

    def test_bhw_cannot_create(self) -> None:
        response = self.login(self.bhw_a).post(
            self.url("type-list"), {"name": "Dental"}
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
