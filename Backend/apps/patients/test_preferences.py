from datetime import date

from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.health_centers.models import HealthCenter
from apps.patients.models import Patient, PatientPreference
from apps.patients.services import create_patient


class PatientPreferenceTests(TestCase):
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
        cls.nurse_a = cls.create_user("nurse.a", User.Role.NURSE_MIDWIFE, cls.center_a)
        cls.bhw_a = cls.create_user("bhw.a", User.Role.BHW, cls.center_a)
        cls.bhw_other = cls.create_user("bhw.o", User.Role.BHW, cls.center_a)
        cls.nurse_b = cls.create_user("nurse.b", User.Role.NURSE_MIDWIFE, cls.center_b)
        cls.patient = create_patient(
            health_center=cls.center_a,
            first_name="Patient",
            last_name="A",
            date_of_birth=date(1990, 1, 1),
            contact_number="09170000000",
        )
        cls.phone_less = create_patient(
            health_center=cls.center_a,
            first_name="Patient",
            last_name="Mail",
            date_of_birth=date(1990, 1, 1),
            email="mail@example.com",
        )
        Patient.objects.filter(pk=cls.patient.pk).update(assigned_bhw=cls.bhw_a)

    @classmethod
    def create_user(cls, username: str, role: str, center: HealthCenter) -> User:
        return User.objects.create_user(
            username=username,
            email=f"{username}@example.com",
            password=cls.password,
            role=role,
            health_center=center,
        )

    @staticmethod
    def client_for(user: User | None) -> APIClient:
        client = APIClient()
        if user is not None:
            client.force_authenticate(user=user)
        return client

    @staticmethod
    def url(patient: Patient) -> str:
        return reverse("patients:preferences", args=[patient.pk])

    def test_anonymous_denied(self) -> None:
        response = self.client_for(None).get(self.url(self.patient))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_default_is_pending_and_not_saved(self) -> None:
        response = self.client_for(self.nurse_a).get(self.url(self.patient))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["consent_status"], "pending")
        self.assertEqual(response.data["preferred_channel"], "sms")
        self.assertEqual(response.data["language"], "en")
        self.assertIsNone(response.data["consent_recorded_at"])
        self.assertFalse(PatientPreference.objects.exists())

    def test_nurse_grants_consent(self) -> None:
        response = self.client_for(self.nurse_a).patch(
            self.url(self.patient),
            {"consent_status": "granted", "language": "fil"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["consent_status"], "granted")
        self.assertEqual(response.data["language"], "fil")
        preference = PatientPreference.objects.get(patient=self.patient)
        self.assertEqual(preference.consent_recorded_by, self.nurse_a)
        self.assertIsNotNone(preference.consent_recorded_at)

    def test_update_writes_audit_row(self) -> None:
        self.client_for(self.nurse_a).patch(
            self.url(self.patient), {"language": "fil"}, format="json"
        )
        log = AuditLog.objects.get()
        self.assertEqual(log.action, AuditLog.Action.UPDATE)
        self.assertEqual(log.target_id, str(self.patient.pk))
        self.assertIn("language", log.changed_fields)

    def test_no_change_writes_no_audit_row(self) -> None:
        self.client_for(self.nurse_a).patch(
            self.url(self.patient), {"language": "en"}, format="json"
        )
        self.assertFalse(AuditLog.objects.exists())

    def test_consent_timestamp_only_moves_with_consent(self) -> None:
        client = self.client_for(self.nurse_a)
        client.patch(
            self.url(self.patient), {"consent_status": "granted"}, format="json"
        )
        first = PatientPreference.objects.get(patient=self.patient)
        client.patch(self.url(self.patient), {"language": "fil"}, format="json")
        second = PatientPreference.objects.get(patient=self.patient)
        self.assertEqual(first.consent_recorded_at, second.consent_recorded_at)

    def test_granted_sms_needs_contact_number(self) -> None:
        response = self.client_for(self.nurse_a).patch(
            self.url(self.phone_less),
            {"consent_status": "granted", "preferred_channel": "sms"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("preferred_channel", response.data)
        self.assertFalse(PatientPreference.objects.exists())

    def test_granted_email_needs_email(self) -> None:
        response = self.client_for(self.nurse_a).patch(
            self.url(self.patient),
            {"consent_status": "granted", "preferred_channel": "email"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_declined_needs_no_contact(self) -> None:
        response = self.client_for(self.nurse_a).patch(
            self.url(self.phone_less),
            {"consent_status": "declined"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_invalid_choice_rejected(self) -> None:
        response = self.client_for(self.nurse_a).patch(
            self.url(self.patient), {"language": "xx"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_inactive_patient_cannot_be_updated(self) -> None:
        Patient.objects.filter(pk=self.patient.pk).update(is_active=False)
        response = self.client_for(self.nurse_a).patch(
            self.url(self.patient), {"language": "fil"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_bhw_reads_assigned_but_cannot_write(self) -> None:
        client = self.client_for(self.bhw_a)
        self.assertEqual(
            client.get(self.url(self.patient)).status_code, status.HTTP_200_OK
        )
        response = client.patch(
            self.url(self.patient), {"language": "fil"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_bhw_cannot_read_unassigned_patient(self) -> None:
        response = self.client_for(self.bhw_other).get(self.url(self.patient))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_cross_center_hidden(self) -> None:
        client = self.client_for(self.nurse_b)
        self.assertEqual(
            client.get(self.url(self.patient)).status_code, status.HTTP_404_NOT_FOUND
        )
        self.assertEqual(
            client.patch(
                self.url(self.patient), {"language": "fil"}, format="json"
            ).status_code,
            status.HTTP_404_NOT_FOUND,
        )
