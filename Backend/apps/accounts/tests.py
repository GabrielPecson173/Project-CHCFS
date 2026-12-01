from django.core.cache import cache
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import User
from apps.health_centers.models import HealthCenter


class AuthApiTests(APITestCase):
    password = "Test-Passw0rd!42"

    @classmethod
    def setUpTestData(cls) -> None:
        center = HealthCenter.objects.create(
            name="Test Center",
            barangay="Test Barangay",
            municipality="Test City",
            province="Test Province",
        )
        User.objects.create_user(
            username="nurse.one",
            email="nurse@example.com",
            password=cls.password,
            role=User.Role.NURSE_MIDWIFE,
            health_center=center,
        )

    def setUp(self) -> None:
        cache.clear()
        self.client = APIClient(enforce_csrf_checks=True)

    def csrf_headers(self) -> dict[str, str]:
        return {"X-CSRFToken": self.client.cookies["csrftoken"].value}

    def login(self, identifier: str, password: str | None = None):
        self.client.get(reverse("accounts:csrf"))
        return self.client.post(
            reverse("accounts:login"),
            {"identifier": identifier, "password": password or self.password},
            format="json",
            headers=self.csrf_headers(),
        )

    def test_login_requires_csrf(self) -> None:
        response = self.client.post(
            reverse("accounts:login"),
            {"identifier": "nurse.one", "password": self.password},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_login_with_username(self) -> None:
        response = self.login("NURSE.ONE")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_login_with_email(self) -> None:
        response = self.login("Nurse@Example.com")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_bad_password_rejected(self) -> None:
        response = self.login("nurse.one", "wrong-password")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_me_requires_auth(self) -> None:
        response = self.client.get(reverse("accounts:me"))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_logout_ends_session(self) -> None:
        self.login("nurse.one")
        response = self.client.post(
            reverse("accounts:logout"),
            headers=self.csrf_headers(),
        )
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        response = self.client.get(reverse("accounts:me"))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)