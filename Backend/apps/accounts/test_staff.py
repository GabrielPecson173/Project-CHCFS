from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.health_centers.models import HealthCenter

Role = User.Role


class StaffListApiTests(APITestCase):
    @classmethod
    def setUpTestData(cls) -> None:
        cls.center_a = cls.create_center("A")
        cls.center_b = cls.create_center("B")
        cls.sysadmin = cls.create_user("sysadmin", Role.SYSTEM_ADMIN, None)
        cls.admin_a = cls.create_user("admin.a", Role.HEALTH_CENTER_ADMIN, cls.center_a)
        cls.nurse_a = cls.create_user("nurse.a", Role.NURSE_MIDWIFE, cls.center_a)
        cls.nurse_a2 = cls.create_user(
            "nurse.a2",
            Role.NURSE_MIDWIFE,
            cls.center_a,
            first_name="Maria",
            last_name="Santos",
        )
        cls.bhw_a = cls.create_user("bhw.a", Role.BHW, cls.center_a)
        cls.inactive_a = cls.create_user("nurse.off", Role.NURSE_MIDWIFE, cls.center_a)
        User.objects.filter(pk=cls.inactive_a.pk).update(is_active=False)
        cls.nurse_b = cls.create_user("nurse.b", Role.NURSE_MIDWIFE, cls.center_b)
        cls.bhw_b = cls.create_user("bhw.b", Role.BHW, cls.center_b)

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
        username: str, role: str, health_center: HealthCenter | None, **extra
    ) -> User:
        return User.objects.create_user(
            username=username,
            email=f"{username}@example.com",
            password="Test-Passw0rd!42",
            role=role,
            health_center=health_center,
            **extra,
        )

    def usernames(self, user: User, **params) -> list[str]:
        self.client.force_authenticate(user=user)
        response = self.client.get(reverse("accounts:staff"), params)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        return [row["username"] for row in response.data["results"]]

    def test_anonymous_denied(self) -> None:
        response = self.client.get(reverse("accounts:staff"))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_bhw_denied(self) -> None:
        self.client.force_authenticate(user=self.bhw_a)
        response = self.client.get(reverse("accounts:staff"))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_center_staff_see_own_center_active_only(self) -> None:
        expected = {"admin.a", "nurse.a", "nurse.a2", "bhw.a"}
        for user in (self.admin_a, self.nurse_a):
            with self.subTest(user=user.username):
                self.assertEqual(set(self.usernames(user)), expected)

    def test_system_admin_sees_all_active_except_system_admins(self) -> None:
        self.assertEqual(
            set(self.usernames(self.sysadmin)),
            {"admin.a", "nurse.a", "nurse.a2", "bhw.a", "nurse.b", "bhw.b"},
        )

    def test_role_filter(self) -> None:
        self.assertEqual(
            set(self.usernames(self.nurse_a, role="nurse_midwife")),
            {"nurse.a", "nurse.a2"},
        )
        self.assertEqual(
            set(self.usernames(self.nurse_a, role="nurse_midwife,health_center_admin")),
            {"nurse.a", "nurse.a2", "admin.a"},
        )
        self.assertEqual(self.usernames(self.nurse_a, role="bhw"), ["bhw.a"])

    def test_system_admin_role_filter_returns_nothing(self) -> None:
        self.assertEqual(self.usernames(self.sysadmin, role="system_admin"), [])

    def test_invalid_role_rejected(self) -> None:
        self.client.force_authenticate(user=self.nurse_a)
        response = self.client.get(reverse("accounts:staff"), {"role": "bogus"})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("role", response.data)

    def test_search(self) -> None:
        self.assertEqual(self.usernames(self.nurse_a, search="maria"), ["nurse.a2"])
        self.assertEqual(
            self.usernames(self.nurse_a, search="maria santos"), ["nurse.a2"]
        )
        self.assertEqual(
            set(self.usernames(self.nurse_a, search="nurse.a")), {"nurse.a", "nurse.a2"}
        )
        self.assertEqual(self.usernames(self.nurse_a, search="zzz"), [])
        self.assertEqual(len(self.usernames(self.nurse_a, search="   ")), 4)

    def test_search_cannot_widen_scope(self) -> None:
        self.assertEqual(self.usernames(self.nurse_a, search="nurse.b"), [])

    def test_fields(self) -> None:
        self.client.force_authenticate(user=self.nurse_a)
        response = self.client.get(reverse("accounts:staff"), {"search": "maria"})
        row = response.data["results"][0]
        self.assertEqual(
            set(row), {"id", "username", "full_name", "role", "health_center"}
        )
        self.assertEqual(row["full_name"], "Maria Santos")
        self.assertEqual(row["health_center"]["id"], self.center_a.pk)
        response = self.client.get(reverse("accounts:staff"), {"search": "bhw.a"})
        self.assertEqual(response.data["results"][0]["full_name"], "bhw.a")
