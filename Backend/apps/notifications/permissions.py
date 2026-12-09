from apps.accounts.models import User
from apps.accounts.permissions import HasRole


class CanManageNotificationSettings(HasRole):
    """System admin: global and any center. Center admin: own center."""

    allowed_roles = frozenset(
        {User.Role.SYSTEM_ADMIN, User.Role.HEALTH_CENTER_ADMIN}
    )


class CanReadNotifications(HasRole):
    """Everyone reads. Selectors do the scoping."""

    allowed_roles = frozenset(User.Role.values)


class CanManageNotifications(HasRole):
    """Retry and cancel."""

    allowed_roles = frozenset(
        {User.Role.HEALTH_CENTER_ADMIN, User.Role.NURSE_MIDWIFE}
    )


class CanSendManualMessages(HasRole):
    """Center staff. System admin has no center, so cannot message patients."""

    allowed_roles = frozenset(User.Role.values) - {User.Role.SYSTEM_ADMIN}


# Sending outside the send window needs a senior role.
URGENT_OVERRIDE_ROLES = frozenset(
    {User.Role.HEALTH_CENTER_ADMIN, User.Role.NURSE_MIDWIFE}
)
