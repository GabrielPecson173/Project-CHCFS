from datetime import date

from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.health_centers.models import HealthCenter
from apps.patients.services import create_patient


class PatientAuditTests(TestCase):
    password = "Test-Passw0rd!42"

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
        cls.nurse_a = User.objects.create_user(
            username="nurse.a",
            email="nurse.a@example.com",
            password=cls.password,
            role=User.Role.NURSE_MIDWIFE,
            health_center=cls.center_a,
        )
        cls.patient_a = create_patient(
            health_center=cls.center_a,
            first_name="Patient",
            last_name="A",
            date_of_birth=date(1990, 1, 1),
            email="a@example.com",
        )
        cls.patient_b = create_patient(
            health_center=cls.center_b,
            first_name="Patient",
            last_name="B",
            date_of_birth=date(1991, 2, 2),
            email="b@example.com",
        )

    def setUp(self) -> None:
        self.client = APIClient()
        self.client.force_authenticate(user=self.nurse_a)

    def detail_url(self, patient) -> str:
        return reverse("patients:detail", args=[patient.pk])

    def test_create_writes_audit_row(self) -> None:
        response = self.client.post(
            reverse("patients:list"),
            {
                "first_name": "New",
                "last_name": "Patient",
                "date_of_birth": "1995-05-05",
                "contact_number": "09171234567",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        log = AuditLog.objects.get()
        self.assertEqual(log.action, AuditLog.Action.CREATE)
        self.assertEqual(log.actor, self.nurse_a)
        self.assertEqual(log.actor_username, "nurse.a")
        self.assertEqual(log.health_center, self.center_a)
        self.assertEqual(log.target_type, "patients.Patient")
        self.assertEqual(log.target_id, str(response.data["id"]))
        self.assertIn("first_name", log.changed_fields)

    def test_failed_create_writes_no_audit_row(self) -> None:
        response = self.client.post(
            reverse("patients:list"), {"first_name": "Only"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(AuditLog.objects.exists())

    def test_update_logs_changed_field_names_only(self) -> None:
        response = self.client.patch(
            self.detail_url(self.patient_a),
            {"first_name": "Renamed", "last_name": "A"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        log = AuditLog.objects.get()
        self.assertEqual(log.action, AuditLog.Action.UPDATE)
        self.assertEqual(log.changed_fields, ["first_name"])
        self.assertNotIn("Renamed", str(log.changed_fields))

    def test_update_without_change_writes_no_audit_row(self) -> None:
        response = self.client.patch(
            self.detail_url(self.patient_a), {"first_name": "Patient"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(AuditLog.objects.exists())

    def test_detail_view_logs_read(self) -> None:
        self.client.get(self.detail_url(self.patient_a))
        log = AuditLog.objects.get()
        self.assertEqual(log.action, AuditLog.Action.READ)
        self.assertEqual(log.target_id, str(self.patient_a.pk))

    def test_list_view_writes_no_audit_row(self) -> None:
        self.client.get(reverse("patients:list"))
        self.assertFalse(AuditLog.objects.exists())

    def test_deactivate_logs_once(self) -> None:
        self.client.delete(self.detail_url(self.patient_a))
        self.client.delete(self.detail_url(self.patient_a))
        logs = AuditLog.objects.filter(action=AuditLog.Action.DEACTIVATE)
        self.assertEqual(logs.count(), 1)

    def test_cross_center_access_writes_no_audit_row(self) -> None:
        self.client.get(self.detail_url(self.patient_b))
        self.client.patch(
            self.detail_url(self.patient_b), {"first_name": "X"}, format="json"
        )
        self.client.delete(self.detail_url(self.patient_b))
        self.assertFalse(AuditLog.objects.exists())

    def test_login_and_logout_are_logged(self) -> None:
        client = APIClient()
        login = client.post(
            reverse("accounts:login"),
            {"identifier": "nurse.a", "password": self.password},
            format="json",
        )
        self.assertEqual(login.status_code, status.HTTP_200_OK)
        logout = client.post(reverse("accounts:logout"))
        self.assertEqual(logout.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(
            list(
                AuditLog.objects.order_by("id").values_list("action", flat=True)
            ),
            [AuditLog.Action.LOGIN, AuditLog.Action.LOGOUT],
        )
