from datetime import date

from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.health_centers.models import HealthCenter
from apps.patients.models import Patient
from apps.patients.selectors import patient_list
from apps.patients.services import create_patient


class BhwScopeTests(TestCase):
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
        cls.bhw_1 = cls.create_user("bhw.1", User.Role.BHW, cls.center_a)
        cls.bhw_2 = cls.create_user("bhw.2", User.Role.BHW, cls.center_a)
        cls.bhw_b = cls.create_user("bhw.b", User.Role.BHW, cls.center_b)

        cls.mine = cls.make_patient(cls.center_a, "Mine", cls.bhw_1)
        cls.theirs = cls.make_patient(cls.center_a, "Theirs", cls.bhw_2)
        cls.unassigned = cls.make_patient(cls.center_a, "Unassigned", None)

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

    @classmethod
    def make_patient(cls, center: HealthCenter, last_name: str, bhw) -> Patient:
        patient = create_patient(
            health_center=center,
            first_name="Scope",
            last_name=last_name,
            date_of_birth=date(1990, 1, 1),
            contact_number="09170000000",
        )
        Patient.objects.filter(pk=patient.pk).update(assigned_bhw=bhw)
        patient.refresh_from_db()
        return patient

    def client_for(self, user: User | None) -> APIClient:
        client = APIClient()
        if user is not None:
            client.force_authenticate(user=user)
        return client

    @staticmethod
    def payload(**overrides) -> dict:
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

    def detail_url(self, patient: Patient) -> str:
        return reverse("patients:detail", args=[patient.pk])

    def listed_ids(self, user: User, **params) -> set[int]:
        response = self.client_for(user).get(self.list_url(), params)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        return {row["id"] for row in response.data["results"]}

    # --- BHW read scope ---

    def test_bhw_lists_only_assigned_patients(self) -> None:
        self.assertEqual(self.listed_ids(self.bhw_1), {self.mine.pk})
        self.assertEqual(self.listed_ids(self.bhw_2), {self.theirs.pk})

    def test_bhw_with_no_assignments_sees_nothing(self) -> None:
        self.assertEqual(self.listed_ids(self.bhw_b), set())

    def test_bhw_detail_assigned_ok(self) -> None:
        response = self.client_for(self.bhw_1).get(self.detail_url(self.mine))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["assigned_bhw"], self.bhw_1.pk)

    def test_bhw_detail_other_bhw_patient_not_found(self) -> None:
        response = self.client_for(self.bhw_1).get(self.detail_url(self.theirs))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_bhw_detail_unassigned_patient_not_found(self) -> None:
        response = self.client_for(self.bhw_1).get(self.detail_url(self.unassigned))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_bhw_search_cannot_reach_unassigned_patients(self) -> None:
        self.assertEqual(self.listed_ids(self.bhw_1, search="Theirs"), set())
        self.assertEqual(self.listed_ids(self.bhw_1, search="Unassigned"), set())
        self.assertEqual(self.listed_ids(self.bhw_1, search="Mine"), {self.mine.pk})
        self.assertEqual(
            self.listed_ids(self.bhw_1, search=str(self.theirs.number)), set()
        )

    def test_bhw_include_inactive_stays_scoped(self) -> None:
        self.assertEqual(
            self.listed_ids(self.bhw_1, include_inactive="true"), {self.mine.pk}
        )

    def test_bhw_loses_access_when_reassigned(self) -> None:
        response = self.client_for(self.nurse_a).patch(
            self.detail_url(self.mine),
            {"assigned_bhw": self.bhw_2.pk},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(self.listed_ids(self.bhw_1), set())
        self.assertEqual(self.listed_ids(self.bhw_2), {self.mine.pk, self.theirs.pk})

    def test_selector_scopes_bhw(self) -> None:
        self.assertEqual(
            list(patient_list(self.bhw_1).values_list("pk", flat=True)),
            [self.mine.pk],
        )

    # --- other roles unchanged ---

    def test_non_bhw_roles_see_whole_center(self) -> None:
        expected = {self.mine.pk, self.theirs.pk, self.unassigned.pk}
        for user in (self.admin_a, self.nurse_a):
            with self.subTest(user=user.username):
                self.assertEqual(self.listed_ids(user), expected)

    def test_system_admin_sees_everything(self) -> None:
        other_center = self.make_patient(self.center_b, "Other", None)
        self.assertEqual(
            self.listed_ids(self.sysadmin),
            {self.mine.pk, self.theirs.pk, self.unassigned.pk, other_center.pk},
        )

    # --- assignment writes ---

    def test_nurse_can_assign_bhw_on_create(self) -> None:
        response = self.client_for(self.nurse_a).post(
            self.list_url(),
            self.payload(assigned_bhw=self.bhw_1.pk),
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["assigned_bhw"], self.bhw_1.pk)

    def test_create_without_bhw_is_unassigned(self) -> None:
        response = self.client_for(self.nurse_a).post(
            self.list_url(), self.payload(), format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertIsNone(response.data["assigned_bhw"])

    def test_admin_can_assign_and_unassign(self) -> None:
        client = self.client_for(self.admin_a)
        assign = client.patch(
            self.detail_url(self.unassigned),
            {"assigned_bhw": self.bhw_1.pk},
            format="json",
        )
        self.assertEqual(assign.status_code, status.HTTP_200_OK)
        self.assertEqual(assign.data["assigned_bhw"], self.bhw_1.pk)
        clear = client.patch(
            self.detail_url(self.unassigned), {"assigned_bhw": None}, format="json"
        )
        self.assertEqual(clear.status_code, status.HTTP_200_OK)
        self.assertIsNone(clear.data["assigned_bhw"])

    def test_cannot_assign_bhw_from_other_center(self) -> None:
        response = self.client_for(self.nurse_a).patch(
            self.detail_url(self.unassigned),
            {"assigned_bhw": self.bhw_b.pk},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("assigned_bhw", response.data)
        self.unassigned.refresh_from_db()
        self.assertIsNone(self.unassigned.assigned_bhw)

    def test_cannot_assign_bhw_from_other_center_on_create(self) -> None:
        response = self.client_for(self.nurse_a).post(
            self.list_url(),
            self.payload(assigned_bhw=self.bhw_b.pk),
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("assigned_bhw", response.data)

    def test_cannot_assign_non_bhw_user(self) -> None:
        response = self.client_for(self.admin_a).patch(
            self.detail_url(self.unassigned),
            {"assigned_bhw": self.nurse_a.pk},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("assigned_bhw", response.data)

    def test_cannot_assign_inactive_bhw(self) -> None:
        User.objects.filter(pk=self.bhw_2.pk).update(is_active=False)
        response = self.client_for(self.admin_a).patch(
            self.detail_url(self.unassigned),
            {"assigned_bhw": self.bhw_2.pk},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cannot_assign_unknown_user(self) -> None:
        response = self.client_for(self.admin_a).patch(
            self.detail_url(self.unassigned),
            {"assigned_bhw": 999999},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    # --- BHW write protection ---

    def test_bhw_cannot_reassign_self(self) -> None:
        response = self.client_for(self.bhw_1).patch(
            self.detail_url(self.mine),
            {"assigned_bhw": self.bhw_2.pk},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.mine.refresh_from_db()
        self.assertEqual(self.mine.assigned_bhw_id, self.bhw_1.pk)

    def test_bhw_cannot_claim_unassigned_patient(self) -> None:
        response = self.client_for(self.bhw_1).patch(
            self.detail_url(self.unassigned),
            {"assigned_bhw": self.bhw_1.pk},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.unassigned.refresh_from_db()
        self.assertIsNone(self.unassigned.assigned_bhw)

    def test_bhw_cannot_delete_assigned_patient(self) -> None:
        response = self.client_for(self.bhw_1).delete(self.detail_url(self.mine))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    # --- FK behaviour ---

    def test_deleting_bhw_unassigns_patient(self) -> None:
        self.bhw_1.delete()
        self.mine.refresh_from_db()
        self.assertIsNone(self.mine.assigned_bhw)
