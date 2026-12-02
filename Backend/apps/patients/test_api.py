from datetime import date

from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.health_centers.models import HealthCenter
from apps.patients.models import Patient
from apps.patients.services import create_patient


class PatientApiTests(TestCase):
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
            contact_number="09170000000",
        )
        # BHW only sees assigned patients.
        Patient.objects.filter(pk=cls.patient_a.pk).update(assigned_bhw=cls.bhw_a)
        cls.patient_a.refresh_from_db()

    @classmethod
    def create_user(
        cls, username: str, role: str, health_center: HealthCenter | None
    ) -> User:
        return User.objects.create_user(
            username=username,
            email=f"{username}@example.com",
            password=cls.password,
            role=role,
            health_center=health_center,
        )

    def client_for(self, user: User | None) -> APIClient:
        client = APIClient()
        if user is not None:
            client.force_authenticate(user=user)
        return client

    @staticmethod
    def payload(**overrides) -> dict[str, str]:
        data = {
            "first_name": "New",
            "last_name": "Patient",
            "date_of_birth": "1995-05-05",
            "contact_number": "09171234567",
        }
        data.update(overrides)
        return data

    def list_url(self) -> str:
        return reverse("patients:list")

    def detail_url(self, patient) -> str:
        return reverse("patients:detail", args=[patient.pk])

    # --- read ---

    def test_anonymous_denied(self) -> None:
        response = self.client_for(None).get(self.list_url())
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_every_role_can_list_own_center_only(self) -> None:
        for user in (self.admin_a, self.nurse_a, self.bhw_a):
            with self.subTest(user=user.username):
                response = self.client_for(user).get(self.list_url())
                self.assertEqual(response.status_code, status.HTTP_200_OK)
                self.assertEqual(
                    [row["id"] for row in response.data["results"]],
                    [self.patient_a.pk],
                )

    def test_system_admin_lists_all_centers(self) -> None:
        response = self.client_for(self.sysadmin).get(self.list_url())
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            {row["id"] for row in response.data["results"]},
            {self.patient_a.pk, self.patient_b.pk},
        )

    def test_list_shape(self) -> None:
        response = self.client_for(self.nurse_a).get(self.list_url())
        self.assertEqual(set(response.data), {"count", "next", "previous", "results"})
        row = response.data["results"][0]
        self.assertEqual(row["patient_number"], "00001")
        self.assertEqual(row["full_name"], "Patient A")
        self.assertEqual(row["health_center"], {"id": self.center_a.pk, "name": "Center A"})
        self.assertEqual(
            set(row),
            {
                "id",
                "patient_number",
                "full_name",
                "first_name",
                "middle_name",
                "last_name",
                "suffix",
                "date_of_birth",
                "sex",
                "contact_number",
                "email",
                "address_line",
                "purok_sitio",
                "barangay",
                "emergency_contact_name",
                "emergency_contact_phone",
                "assigned_bhw",
                "is_active",
                "deactivated_at",
                "health_center",
                "created_at",
                "updated_at",
            },
        )

    def test_list_is_paginated(self) -> None:
        for index in range(25):
            create_patient(
                health_center=self.center_a,
                first_name="Bulk",
                last_name=f"Patient {index}",
                date_of_birth=date(2000, 1, 1),
                contact_number="09171112222",
            )
        client = self.client_for(self.nurse_a)

        first = client.get(self.list_url())
        self.assertEqual(first.status_code, status.HTTP_200_OK)
        self.assertEqual(first.data["count"], 26)
        self.assertEqual(len(first.data["results"]), 20)
        self.assertIsNotNone(first.data["next"])
        self.assertIsNone(first.data["previous"])
        self.assertEqual(first.data["results"][0]["patient_number"], "00001")
        self.assertEqual(first.data["results"][-1]["patient_number"], "00020")

        second = client.get(self.list_url(), {"page": 2})
        self.assertEqual(second.status_code, status.HTTP_200_OK)
        self.assertEqual(len(second.data["results"]), 6)
        self.assertIsNone(second.data["next"])
        self.assertIsNotNone(second.data["previous"])
        self.assertEqual(second.data["results"][0]["patient_number"], "00021")
        self.assertEqual(second.data["results"][-1]["patient_number"], "00026")

    def test_list_page_out_of_range_not_found(self) -> None:
        response = self.client_for(self.nurse_a).get(self.list_url(), {"page": 99})
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_detail_own_center_ok(self) -> None:
        response = self.client_for(self.bhw_a).get(self.detail_url(self.patient_a))
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_detail_other_center_not_found(self) -> None:
        response = self.client_for(self.nurse_a).get(self.detail_url(self.patient_b))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    # --- create ---

    def test_nurse_and_admin_can_create(self) -> None:
        for user in (self.nurse_a, self.admin_a):
            with self.subTest(user=user.username):
                response = self.client_for(user).post(
                    self.list_url(), self.payload(), format="json"
                )
                self.assertEqual(response.status_code, status.HTTP_201_CREATED)
                self.assertEqual(response.data["health_center"]["id"], self.center_a.pk)

    def test_create_saves_all_fields(self) -> None:
        response = self.client_for(self.nurse_a).post(
            self.list_url(),
            self.payload(
                middle_name="Santos",
                suffix="Jr.",
                sex="female",
                address_line="12 Rizal St",
                purok_sitio="Purok 3",
                barangay="Barangay A",
                emergency_contact_name="Maria Patient",
                emergency_contact_phone="09170000001",
            ),
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["full_name"], "New Santos Patient Jr.")
        self.assertEqual(response.data["sex"], "female")
        self.assertEqual(response.data["purok_sitio"], "Purok 3")
        self.assertEqual(response.data["emergency_contact_phone"], "09170000001")

    def test_create_rejects_invalid_sex(self) -> None:
        response = self.client_for(self.nurse_a).post(
            self.list_url(), self.payload(sex="other"), format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("sex", response.data)

    def test_create_numbers_are_sequential(self) -> None:
        client = self.client_for(self.nurse_a)
        first = client.post(self.list_url(), self.payload(), format="json")
        second = client.post(self.list_url(), self.payload(), format="json")
        self.assertEqual(first.data["patient_number"], "00002")
        self.assertEqual(second.data["patient_number"], "00003")

    def test_bhw_cannot_create(self) -> None:
        response = self.client_for(self.bhw_a).post(
            self.list_url(), self.payload(), format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_system_admin_cannot_create(self) -> None:
        response = self.client_for(self.sysadmin).post(
            self.list_url(), self.payload(), format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_create_ignores_client_supplied_center_and_number(self) -> None:
        response = self.client_for(self.nurse_a).post(
            self.list_url(),
            self.payload(health_center=self.center_b.pk, number=99),
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["health_center"]["id"], self.center_a.pk)
        self.assertEqual(response.data["patient_number"], "00002")

    def test_create_requires_names_and_birth_date(self) -> None:
        response = self.client_for(self.nurse_a).post(
            self.list_url(), {"contact_number": "09171234567"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            set(response.data), {"first_name", "last_name", "date_of_birth"}
        )

    def test_create_rejects_blank_names(self) -> None:
        response = self.client_for(self.nurse_a).post(
            self.list_url(),
            self.payload(first_name="   ", last_name=""),
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(set(response.data), {"first_name", "last_name"})

    def test_create_requires_a_contact_method(self) -> None:
        response = self.client_for(self.nurse_a).post(
            self.list_url(), self.payload(contact_number=""), format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(set(response.data), {"contact_number", "email"})

    def test_create_with_email_only(self) -> None:
        response = self.client_for(self.nurse_a).post(
            self.list_url(),
            self.payload(contact_number="", email="New@Example.com"),
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["email"], "new@example.com")

    def test_create_rejects_future_birth_date(self) -> None:
        response = self.client_for(self.nurse_a).post(
            self.list_url(), self.payload(date_of_birth="2999-01-01"), format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("date_of_birth", response.data)

    # --- update ---

    def test_nurse_can_patch_own_center(self) -> None:
        response = self.client_for(self.nurse_a).patch(
            self.detail_url(self.patient_a),
            {"first_name": "Renamed"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["first_name"], "Renamed")
        self.assertEqual(response.data["full_name"], "Renamed A")
        self.assertEqual(response.data["patient_number"], "00001")

    def test_patch_cannot_change_number_or_center(self) -> None:
        response = self.client_for(self.nurse_a).patch(
            self.detail_url(self.patient_a),
            {"number": 50, "health_center": self.center_b.pk},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["patient_number"], "00001")
        self.assertEqual(response.data["health_center"]["id"], self.center_a.pk)

    def test_patch_cannot_remove_last_contact_method(self) -> None:
        response = self.client_for(self.nurse_a).patch(
            self.detail_url(self.patient_a), {"email": ""}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_patch_can_swap_contact_method(self) -> None:
        response = self.client_for(self.nurse_a).patch(
            self.detail_url(self.patient_a),
            {"email": "", "contact_number": "09179999999"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_bhw_cannot_patch(self) -> None:
        response = self.client_for(self.bhw_a).patch(
            self.detail_url(self.patient_a), {"first_name": "X"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_system_admin_cannot_patch(self) -> None:
        response = self.client_for(self.sysadmin).patch(
            self.detail_url(self.patient_a), {"first_name": "X"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_patch_other_center_not_found(self) -> None:
        response = self.client_for(self.nurse_a).patch(
            self.detail_url(self.patient_b), {"first_name": "X"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_put_not_allowed(self) -> None:
        response = self.client_for(self.nurse_a).put(
            self.detail_url(self.patient_a), self.payload(), format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

    # --- deactivate ---

    def test_delete_soft_deactivates(self) -> None:
        client = self.client_for(self.nurse_a)
        response = client.delete(self.detail_url(self.patient_a))
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.patient_a.refresh_from_db()
        self.assertFalse(self.patient_a.is_active)
        self.assertIsNotNone(self.patient_a.deactivated_at)
        self.assertEqual(client.get(self.list_url()).data["results"], [])
        included = client.get(self.list_url(), {"include_inactive": "true"})
        self.assertEqual(
            [row["id"] for row in included.data["results"]], [self.patient_a.pk]
        )
        detail = client.get(self.detail_url(self.patient_a))
        self.assertEqual(detail.status_code, status.HTTP_200_OK)
        self.assertFalse(detail.data["is_active"])
        self.assertIsNotNone(detail.data["deactivated_at"])

    def test_deactivated_number_not_reused(self) -> None:
        client = self.client_for(self.nurse_a)
        client.delete(self.detail_url(self.patient_a))
        response = client.post(self.list_url(), self.payload(), format="json")
        self.assertEqual(response.data["patient_number"], "00002")

    def test_bhw_cannot_delete(self) -> None:
        response = self.client_for(self.bhw_a).delete(self.detail_url(self.patient_a))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.patient_a.refresh_from_db()
        self.assertTrue(self.patient_a.is_active)

    def test_delete_other_center_not_found(self) -> None:
        response = self.client_for(self.nurse_a).delete(self.detail_url(self.patient_b))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.patient_b.refresh_from_db()
        self.assertTrue(self.patient_b.is_active)