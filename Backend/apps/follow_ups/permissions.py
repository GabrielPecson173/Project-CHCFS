from rest_framework.permissions import SAFE_METHODS, BasePermission
from rest_framework.request import Request
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.accounts.permissions import HasRole


class CanReadFollowUps(HasRole):
    allowed_roles = frozenset(User.Role.values)


class CanManageFollowUps(HasRole):
    """Create, assign, close, escalate. BHW cannot (rule 5)."""

    allowed_roles = frozenset(
        {User.Role.HEALTH_CENTER_ADMIN, User.Role.NURSE_MIDWIFE}
    )


class CanLogContactAttempts(HasRole):
    """BHW included. The model limits a BHW to assigned patients."""

    allowed_roles = frozenset(
        {
            User.Role.HEALTH_CENTER_ADMIN,
            User.Role.NURSE_MIDWIFE,
            User.Role.BHW,
        }
    )


class CanResolveEscalations(HasRole):
    allowed_roles = frozenset({User.Role.HEALTH_CENTER_ADMIN})


class FollowUpPermission(BasePermission):
    """Everyone reads (scoped by selectors). Admin and nurse/midwife write."""

    def has_permission(self, request: Request, view: APIView) -> bool:
        permission_class = (
            CanReadFollowUps
            if request.method in SAFE_METHODS
            else CanManageFollowUps
        )
        return permission_class().has_permission(request, view)
