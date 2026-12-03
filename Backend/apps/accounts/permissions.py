from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.views import APIView

from apps.accounts.models import User


class HasRole(BasePermission):
    allowed_roles: frozenset[str] = frozenset()

    def has_permission(self, request: Request, view: APIView) -> bool:
        user = request.user
        return bool(user.is_authenticated and user.role in self.allowed_roles)


class IsSystemAdmin(HasRole):
    allowed_roles = frozenset({User.Role.SYSTEM_ADMIN})


class IsHealthCenterAdmin(HasRole):
    allowed_roles = frozenset({User.Role.HEALTH_CENTER_ADMIN})


class IsNurseMidwife(HasRole):
    allowed_roles = frozenset({User.Role.NURSE_MIDWIFE})


class IsBHW(HasRole):
    allowed_roles = frozenset({User.Role.BHW})


class CanListStaff(HasRole):
    """Pickers for assignment. BHW cannot browse staff."""

    allowed_roles = frozenset(
        {
            User.Role.SYSTEM_ADMIN,
            User.Role.HEALTH_CENTER_ADMIN,
            User.Role.NURSE_MIDWIFE,
        }
    )
