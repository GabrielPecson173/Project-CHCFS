from rest_framework.permissions import SAFE_METHODS, BasePermission
from rest_framework.request import Request
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.accounts.permissions import HasRole


class CanReadPatients(HasRole):
    allowed_roles = frozenset(User.Role.values)


class CanManagePatients(HasRole):
    allowed_roles = frozenset(
        {User.Role.HEALTH_CENTER_ADMIN, User.Role.NURSE_MIDWIFE}
    )


class PatientPermission(BasePermission):
    def has_permission(self, request: Request, view: APIView) -> bool:
        permission_class = (
            CanReadPatients if request.method in SAFE_METHODS else CanManagePatients
        )
        return permission_class().has_permission(request, view)