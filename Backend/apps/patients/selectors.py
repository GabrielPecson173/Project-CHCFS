from datetime import date

from django.contrib.auth.models import AnonymousUser
from django.db.models import Q, QuerySet

from apps.accounts.models import User
from apps.accounts.selectors import scope_to_health_center
from apps.patients.models import Patient, PatientPreference

SEARCH_MAX_LENGTH = 100
# Patient.number is a 32-bit integer column. Longer digit strings cannot match.
NUMBER_MAX_DIGITS = 9

NAME_FIELDS = ("first_name", "middle_name", "last_name", "suffix")


def _name_condition(term: str) -> Q:
    """Every word must match at least one name field."""
    condition = Q()
    for word in term.split():
        word_condition = Q()
        for field in NAME_FIELDS:
            word_condition |= Q(**{f"{field}__icontains": word})
        condition &= word_condition
    return condition


def _parse_date(term: str) -> date | None:
    try:
        return date.fromisoformat(term)
    except ValueError:
        return None


def _scope_to_assigned_bhw(
    queryset: QuerySet[Patient], user: User | AnonymousUser
) -> QuerySet[Patient]:
    """BHW users only see patients assigned to them. Other roles unchanged."""
    if getattr(user, "role", None) == User.Role.BHW:
        return queryset.filter(assigned_bhw=user)
    return queryset


def patient_list(
    user: User | AnonymousUser,
    *,
    include_inactive: bool = False,
    search: str = "",
) -> QuerySet[Patient]:
    queryset = scope_to_health_center(
        Patient.objects.select_related("health_center"), user
    )
    queryset = _scope_to_assigned_bhw(queryset, user)
    if not include_inactive:
        queryset = queryset.filter(is_active=True)

    term = search.strip()[:SEARCH_MAX_LENGTH]
    if term:
        condition = (
            _name_condition(term)
            | Q(contact_number__icontains=term)
            | Q(email__icontains=term)
        )
        if term.isascii() and term.isdigit() and len(term) <= NUMBER_MAX_DIGITS:
            condition |= Q(number=int(term))
        birthday = _parse_date(term)
        if birthday is not None:
            condition |= Q(date_of_birth=birthday)
        queryset = queryset.filter(condition)
    return queryset


def get_preference(patient: Patient) -> PatientPreference:
    """Saved preference, or an unsaved default (consent pending)."""
    try:
        return patient.preference
    except PatientPreference.DoesNotExist:
        return PatientPreference(patient=patient)
