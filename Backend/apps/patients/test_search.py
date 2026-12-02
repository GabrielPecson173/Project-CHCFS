from datetime import date

from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.health_centers.models import HealthCenter
from apps.patients.services import create_patient


class PatientSearchTests(TestCase):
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
        cls.sysadmin = User.objects.create_user(
            username="sysadmin",
            email="sysadmin@example.com",
            password=cls.password,
            role=User.Role.SYSTEM_ADMIN,
            health_center=None,
        )
        cls.nurse_a = User.objects.create_user(
            username="nurse.a",
            email="nurse.a@example.com",
            password=cls.password,
            role=User.Role.NURSE_MIDWIFE,
            health_center=cls.center_a,
        )
        cls.maria = create_patient(
            health_center=cls.center_a,
            first_name="Maria",
            last_name="Santos",
            date_of_birth=date(1990, 1, 1),
            contact_number="09171234567",
            email="maria.santos@example.com",
        )
        cls.juan = create_patient(
            health_center=cls.center_a,
            first_name="Juan",
            middle_name="Reyes",
            last_name="Dela Cruz",
            date_of_birth=date(1985, 3, 3),
            contact_number="09189998888",
        )
        cls.maria_lopez = create_patient(
            health_center=cls.center_b,
            first_name="Maria",
            last_name="Lopez",
            date_of_birth=date(1992, 4, 4),
            email="lopez@example.com",
        )

    def search(self, user: User, term: str, **extra: str) -> list[int]:
        client = APIClient()
        client.force_authenticate(user=user)
        response = client.get(
            reverse("patients:list"), {"search": term, **extra}
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        return [row["id"] for row in response.data["results"]]

    def test_search_by_name_is_case_insensitive(self) -> None:
        for term in ("maria", "MARIA", "santos", "  Santos  "):
            with self.subTest(term=term):
                self.assertEqual(self.search(self.nurse_a, term), [self.maria.pk])

    def test_search_by_full_name_words(self) -> None:
        self.assertEqual(self.search(self.nurse_a, "maria santos"), [self.maria.pk])
        self.assertEqual(self.search(self.nurse_a, "santos maria"), [self.maria.pk])
        self.assertEqual(self.search(self.nurse_a, "juan cruz"), [self.juan.pk])

    def test_search_by_middle_name(self) -> None:
        self.assertEqual(self.search(self.nurse_a, "reyes"), [self.juan.pk])

    def test_search_words_must_all_match(self) -> None:
        self.assertEqual(self.search(self.nurse_a, "maria cruz"), [])

    def test_search_by_birth_date(self) -> None:
        self.assertEqual(self.search(self.nurse_a, "1990-01-01"), [self.maria.pk])
        self.assertEqual(self.search(self.nurse_a, "1985-03-03"), [self.juan.pk])

    def test_search_by_contact_number(self) -> None:
        self.assertEqual(self.search(self.nurse_a, "9998888"), [self.juan.pk])

    def test_search_by_email(self) -> None:
        self.assertEqual(
            self.search(self.nurse_a, "maria.santos@"), [self.maria.pk]
        )

    def test_search_by_patient_number(self) -> None:
        for term in ("00001", " 00001 "):
            with self.subTest(term=term):
                self.assertEqual(self.search(self.nurse_a, term), [self.maria.pk])
        self.assertEqual(self.search(self.nurse_a, "00002"), [self.juan.pk])

    def test_blank_search_returns_everything_in_scope(self) -> None:
        for term in ("", "   "):
            with self.subTest(term=term):
                self.assertEqual(
                    self.search(self.nurse_a, term), [self.maria.pk, self.juan.pk]
                )

    def test_no_match_returns_empty(self) -> None:
        self.assertEqual(self.search(self.nurse_a, "zzzzz"), [])

    def test_search_never_leaks_other_center(self) -> None:
        self.assertEqual(self.search(self.nurse_a, "lopez"), [])
        self.assertEqual(self.search(self.nurse_a, "1992-04-04"), [])

    def test_system_admin_searches_all_centers(self) -> None:
        self.assertEqual(
            self.search(self.sysadmin, "maria"),
            [self.maria.pk, self.maria_lopez.pk],
        )

    def test_search_respects_include_inactive(self) -> None:
        self.juan.is_active = False
        self.juan.save(update_fields=["is_active", "updated_at"])
        self.assertEqual(self.search(self.nurse_a, "juan"), [])
        self.assertEqual(
            self.search(self.nurse_a, "juan", include_inactive="true"),
            [self.juan.pk],
        )

    def test_search_with_odd_input_does_not_error(self) -> None:
        for term in ("²", "9" * 40, "2024-13-45", "%", "_"):
            with self.subTest(term=term):
                self.search(self.nurse_a, term)
