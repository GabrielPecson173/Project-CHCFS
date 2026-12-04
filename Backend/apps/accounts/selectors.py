from django.contrib.auth.models import AnonymousUser
from django.db.models import Q, QuerySet

from apps.accounts.models import User

SEARCH_MAX_LENGTH = 100

STAFF_NAME_FIELDS = ("username", "first_name", "last_name")
ACCOUNT_SEARCH_FIELDS = (*STAFF_NAME_FIELDS, "email")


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


def _search_words(
    queryset: QuerySet[User],
    term: str,
    fields: tuple[str, ...],
) -> QuerySet[User]:
    """Every word must match at least one of the fields."""
    for word in term.strip()[:SEARCH_MAX_LENGTH].split():
        condition = Q()
        for field in fields:
            condition |= Q(**{f"{field}__icontains": word})
        queryset = queryset.filter(condition)
    return queryset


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
    queryset = _search_words(queryset, search, STAFF_NAME_FIELDS)
    return queryset.order_by("first_name", "last_name", "username", "id")


def account_list(
    user: User | AnonymousUser,
    *,
    roles: list[str] | None = None,
    health_center: int | None = None,
    is_active: bool | None = None,
    search: str = "",
) -> QuerySet[User]:
    """Every account in the user's scope, inactive and system admins included."""
    queryset = user_list(user)
    if roles:
        queryset = queryset.filter(role__in=roles)
    if health_center is not None:
        queryset = queryset.filter(health_center_id=health_center)
    if is_active is not None:
        queryset = queryset.filter(is_active=is_active)
    queryset = _search_words(queryset, search, ACCOUNT_SEARCH_FIELDS)
    return queryset.order_by("first_name", "last_name", "username", "id")
