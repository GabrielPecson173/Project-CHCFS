from django.contrib.auth.models import AnonymousUser
from django.db.models import Q, QuerySet

from apps.accounts.models import User

SEARCH_MAX_LENGTH = 100

STAFF_NAME_FIELDS = ("username", "first_name", "last_name")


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


def staff_list(
    user: User | AnonymousUser,
    *,
    roles: list[str] | None = None,
    search: str = "",
) -> QuerySet[User]:
    """Active, assignable people in the user's scope. System admins never listed."""
    queryset = user_list(user).filter(is_active=True).exclude(
        role=User.Role.SYSTEM_ADMIN
    )
    if roles:
        queryset = queryset.filter(role__in=roles)

    term = search.strip()[:SEARCH_MAX_LENGTH]
    # Every word must match at least one name field.
    for word in term.split():
        condition = Q()
        for field in STAFF_NAME_FIELDS:
            condition |= Q(**{f"{field}__icontains": word})
        queryset = queryset.filter(condition)
    return queryset.order_by("first_name", "last_name", "username", "id")
