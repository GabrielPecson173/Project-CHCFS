from django.contrib.auth.models import AnonymousUser
from django.db.models import QuerySet

from apps.accounts.models import User


def scope_to_health_center(
    queryset: QuerySet,
    user: User | AnonymousUser,
    lookup: str = "health_center_id",
) -> QuerySet:
    if not user.is_authenticated or not user.is_active:
        return queryset.none()
    if user.role == User.Role.SYSTEM_ADMIN:
        return queryset
    if user.health_center_id is None:
        return queryset.none()
    return queryset.filter(**{lookup: user.health_center_id})


def user_list(user: User | AnonymousUser) -> QuerySet[User]:
    return scope_to_health_center(User.objects.select_related("health_center"), user)