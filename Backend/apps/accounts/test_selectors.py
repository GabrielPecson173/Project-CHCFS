from django.contrib.auth.models import AnonymousUser
from django.test import TestCase

from apps.accounts.models import User
from apps.accounts.selectors import scope_to_health_center, user_list
from apps.health_centers.models import HealthCenter
from apps.health_centers.selectors import health_center_list


class SelectorTests(TestCase):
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
        cls.bhw_b = cls.create_user("bhw.b", User.Role.BHW, cls.center_b)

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

    def test_scope_anonymous_gets_nothing(self) -> None:
        queryset = scope_to_health_center(User.objects.all(), AnonymousUser())
        self.assertFalse(queryset.exists())

    def test_scope_inactive_user_gets_nothing(self) -> None:
        inactive = self.create_user("inactive", User.Role.NURSE_MIDWIFE, self.center_a)
        inactive.is_active = False
        inactive.save(update_fields=["is_active"])
        queryset = scope_to_health_center(User.objects.all(), inactive)
        self.assertFalse(queryset.exists())

    def test_scope_user_without_center_gets_nothing(self) -> None:
        # DB constraint blocks this state, so build it in memory.
        orphan = User(
            username="orphan",
            role=User.Role.NURSE_MIDWIFE,
            health_center=None,
            is_active=True,
        )
        queryset = scope_to_health_center(User.objects.all(), orphan)
        self.assertFalse(queryset.exists())

    def test_scope_system_admin_gets_all(self) -> None:
        queryset = scope_to_health_center(User.objects.all(), self.sysadmin)
        self.assertEqual(queryset.count(), User.objects.count())

    def test_scope_center_user_gets_own_center_only(self) -> None:
        queryset = scope_to_health_center(User.objects.all(), self.nurse_a)
        self.assertEqual(
            set(queryset.values_list("username", flat=True)),
            {"admin.a", "nurse.a"},
        )

    def test_user_list_scoped(self) -> None:
        self.assertEqual(
            set(user_list(self.bhw_b).values_list("username", flat=True)),
            {"bhw.b"},
        )
        self.assertEqual(user_list(self.sysadmin).count(), User.objects.count())
        self.assertFalse(user_list(AnonymousUser()).exists())

    def test_health_center_list_scoped(self) -> None:
        self.assertEqual(
            set(health_center_list(self.sysadmin)),
            {self.center_a, self.center_b},
        )
        self.assertEqual(set(health_center_list(self.nurse_a)), {self.center_a})
        self.assertEqual(set(health_center_list(self.bhw_b)), {self.center_b})
        self.assertFalse(health_center_list(AnonymousUser()).exists())