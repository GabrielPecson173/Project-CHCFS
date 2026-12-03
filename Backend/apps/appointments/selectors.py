from datetime import date

from django.contrib.auth.models import AnonymousUser
from django.db.models import Q, QuerySet
from django.db.models.functions import Lower

from apps.accounts.models import User
from apps.accounts.selectors import scope_to_health_center
from apps.appointments.models import Appointment, AppointmentType

SEARCH_MAX_LENGTH = 100
# Patient.number is a 32-bit integer column. Longer digit strings cannot match.
NUMBER_MAX_DIGITS = 9

PATIENT_NAME_FIELDS = (
    "patient__first_name",
    "patient__middle_name",
    "patient__last_name",
    "patient__suffix",
)


# Public sort keys. Each ends with "id" so pagination is stable.
ORDERINGS = {
    "scheduled_at": ("scheduled_at", "id"),
    "-scheduled_at": ("-scheduled_at", "-id"),
    "created_at": ("created_at", "id"),
    "-created_at": ("-created_at", "-id"),
    "patient": (
        Lower("patient__first_name").asc(),
        Lower("patient__last_name").asc(),
        "-scheduled_at",
        "-id",
    ),
    "-patient": (
        Lower("patient__first_name").desc(),
        Lower("patient__last_name").desc(),
        "-scheduled_at",
        "-id",
    ),
}


def _patient_name_condition(term: str) -> Q:
    """Every word must match at least one patient name field."""
    condition = Q()
    for word in term.split():
        word_condition = Q()
        for field in PATIENT_NAME_FIELDS:
            word_condition |= Q(**{f"{field}__icontains": word})
        condition &= word_condition
    return condition


def _scope_to_assigned_bhw(
    queryset: QuerySet[Appointment], user: User | AnonymousUser
) -> QuerySet[Appointment]:
    """BHW users only see appointments of patients assigned to them."""
    if getattr(user, "role", None) == User.Role.BHW:
        return queryset.filter(patient__assigned_bhw=user)
    return queryset


def appointment_type_list(
    user: User | AnonymousUser,
    *,
    include_inactive: bool = False,
) -> QuerySet[AppointmentType]:
    queryset = scope_to_health_center(
        AppointmentType.objects.select_related("health_center"), user
    )
    if not include_inactive:
        queryset = queryset.filter(is_active=True)
    return queryset


def appointment_list(
    user: User | AnonymousUser,
    *,
    status: str = "",
    patient_id: int | None = None,
    appointment_type_id: int | None = None,
    assigned_staff_id: int | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    search: str = "",
    statuses: list[str] | None = None,
    appointment_type_ids: list[int] | None = None,
    ordering: str = "",
) -> QuerySet[Appointment]:
    queryset = scope_to_health_center(
        Appointment.objects.select_related(
            "patient",
            "health_center",
            "appointment_type",
            "assigned_staff",
        ),
        user,
    )
    queryset = _scope_to_assigned_bhw(queryset, user)

    if status:
        queryset = queryset.filter(status=status)
    if statuses:
        queryset = queryset.filter(status__in=statuses)
    if appointment_type_ids:
        queryset = queryset.filter(appointment_type_id__in=appointment_type_ids)
    if patient_id is not None:
        queryset = queryset.filter(patient_id=patient_id)
    if appointment_type_id is not None:
        queryset = queryset.filter(appointment_type_id=appointment_type_id)
    if assigned_staff_id is not None:
        queryset = queryset.filter(assigned_staff_id=assigned_staff_id)
    # Inclusive range on local calendar day. Used by the calendar view.
    if date_from is not None:
        queryset = queryset.filter(scheduled_at__date__gte=date_from)
    if date_to is not None:
        queryset = queryset.filter(scheduled_at__date__lte=date_to)

    term = search.strip()[:SEARCH_MAX_LENGTH]
    if term:
        condition = _patient_name_condition(term)
        if term.isascii() and term.isdigit() and len(term) <= NUMBER_MAX_DIGITS:
            condition |= Q(patient__number=int(term))
        queryset = queryset.filter(condition)
    if ordering:
        queryset = queryset.order_by(*ORDERINGS[ordering])
    return queryset
