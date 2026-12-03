from rest_framework.permissions import SAFE_METHODS, BasePermission
from rest_framework.request import Request
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.accounts.permissions import HasRole


class CanReadAppointments(HasRole):
    allowed_roles = frozenset(User.Role.values)


class CanManageAppointments(HasRole):
    allowed_roles = frozenset(
        {User.Role.HEALTH_CENTER_ADMIN, User.Role.NURSE_MIDWIFE}
    )


class AppointmentPermission(BasePermission):
    """Everyone reads (scoped by selectors). Admin and nurse/midwife write."""

    def has_permission(self, request: Request, view: APIView) -> bool:
        permission_class = (
            CanReadAppointments
            if request.method in SAFE_METHODS
            else CanManageAppointments
        )
        return permission_class().has_permission(request, view)
