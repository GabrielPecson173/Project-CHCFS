from django.contrib.auth.models import AnonymousUser
from django.test import TestCase
from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.test import APIRequestFactory

from apps.accounts.models import User
from apps.accounts.permissions import (
    HasRole,
    IsBHW,
    IsHealthCenterAdmin,
    IsNurseMidwife,
    IsSystemAdmin,
)
from apps.health_centers.models import HealthCenter


class RolePermissionTests(TestCase):
    permission_by_role: dict[str, type[BasePermission]] = {
        User.Role.SYSTEM_ADMIN: IsSystemAdmin,
        User.Role.HEALTH_CENTER_ADMIN: IsHealthCenterAdmin,
        User.Role.NURSE_MIDWIFE: IsNurseMidwife,
        User.Role.BHW: IsBHW,
    }

    @classmethod
    def setUpTestData(cls) -> None:
        center = HealthCenter.objects.create(
            name="Test Center",
            barangay="Test Barangay",
            municipality="Test City",
            province="Test Province",
        )
        cls.users: dict[str, User] = {
            role: User.objects.create_user(
                username=f"user.{role}",
                email=f"{role}@example.com",
                password="Test-Passw0rd!42",
                role=role,
                health_center=None if role == User.Role.SYSTEM_ADMIN else center,
            )
            for role in User.Role.values
        }

    def make_request(self, user: User | AnonymousUser) -> Request:
        request = Request(APIRequestFactory().get("/"))
        request.user = user
        return request

    def test_each_permission_allows_only_its_role(self) -> None:
        for allowed_role, permission_class in self.permission_by_role.items():
            for role, user in self.users.items():
                with self.subTest(permission=permission_class.__name__, role=role):
                    result = permission_class().has_permission(
                        self.make_request(user), view=None
                    )
                    self.assertEqual(result, role == allowed_role)

    def test_anonymous_denied_by_every_permission(self) -> None:
        request = self.make_request(AnonymousUser())
        for permission_class in self.permission_by_role.values():
            with self.subTest(permission=permission_class.__name__):
                self.assertFalse(permission_class().has_permission(request, view=None))

    def test_base_has_role_denies_everyone(self) -> None:
        for role, user in self.users.items():
            with self.subTest(role=role):
                self.assertFalse(
                    HasRole().has_permission(self.make_request(user), view=None)
                )