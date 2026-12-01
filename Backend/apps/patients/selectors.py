from django.contrib.auth.models import AnonymousUser
from django.db.models import Q, QuerySet

from apps.accounts.models import User
from apps.accounts.selectors import scope_to_health_center
from apps.patients.models import Patient

SEARCH_MAX_LENGTH = 100
# Patient.number is a 32-bit integer column. Longer digit strings cannot match.
NUMBER_MAX_DIGITS = 9


def patient_list(
    user: User | AnonymousUser,
    *,
    include_inactive: bool = False,
    search: str = "",
) -> QuerySet[Patient]:
    queryset = scope_to_health_center(
        Patient.objects.select_related("health_center"), user
    )
    if not include_inactive:
        queryset = queryset.filter(is_active=True)

    term = search.strip()[:SEARCH_MAX_LENGTH]
    if term:
        condition = (
            Q(full_name__icontains=term)
            | Q(contact_number__icontains=term)
            | Q(email__icontains=term)
        )
        if term.isascii() and term.isdigit() and len(term) <= NUMBER_MAX_DIGITS:
            condition |= Q(number=int(term))
        queryset = queryset.filter(condition)
    return queryset