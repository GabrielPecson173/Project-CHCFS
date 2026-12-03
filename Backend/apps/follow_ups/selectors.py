from datetime import datetime

from django.contrib.auth.models import AnonymousUser
from django.db.models import (
    BooleanField,
    Exists,
    ExpressionWrapper,
    OuterRef,
    Q,
    QuerySet,
)
from django.utils import timezone

from apps.accounts.models import User
from apps.accounts.selectors import scope_to_health_center
from apps.appointments.models import Appointment
from apps.follow_ups.models import Escalation, FollowUp

# Rule 1: overdue is calculated, never stored.
OVERDUE_APPOINTMENT_STATUSES = (
    Appointment.Status.SCHEDULED,
    Appointment.Status.CONFIRMED,
    Appointment.Status.MISSED,
)


def overdue_condition(now: datetime) -> Q:
    """Open follow-up whose appointment time has passed and is still unresolved."""
    return Q(
        closed_at__isnull=True,
        appointment__scheduled_at__lt=now,
        appointment__status__in=OVERDUE_APPOINTMENT_STATUSES,
    )


def _scope_to_assigned_bhw(
    queryset: QuerySet[FollowUp], user: User | AnonymousUser
) -> QuerySet[FollowUp]:
    """BHW users only see follow-ups of patients assigned to them."""
    if getattr(user, "role", None) == User.Role.BHW:
        return queryset.filter(appointment__patient__assigned_bhw=user)
    return queryset


def follow_up_list(
    user: User | AnonymousUser,
    *,
    is_open: bool | None = None,
    overdue: bool | None = None,
    escalated: bool | None = None,
    assigned_to_id: int | None = None,
    patient_id: int | None = None,
    now: datetime | None = None,
) -> QuerySet[FollowUp]:
    """Scoped follow-ups. Adds `is_overdue` and `has_active_escalation` flags.

    `overdue=True` orders oldest appointment first.
    """
    now = now or timezone.now()
    queryset = scope_to_health_center(
        FollowUp.objects.select_related(
            "appointment__patient",
            "appointment__appointment_type",
            "health_center",
            "assigned_to",
        ),
        user,
    )
    queryset = _scope_to_assigned_bhw(queryset, user).annotate(
        is_overdue=ExpressionWrapper(overdue_condition(now), output_field=BooleanField()),
        has_active_escalation=Exists(
            Escalation.objects.filter(follow_up=OuterRef("pk"), resolved_at__isnull=True)
        ),
    )

    if is_open is not None:
        queryset = queryset.filter(closed_at__isnull=is_open)
    if overdue is not None:
        queryset = queryset.filter(is_overdue=overdue)
        if overdue:
            queryset = queryset.order_by("appointment__scheduled_at", "id")
    if escalated is not None:
        queryset = queryset.filter(has_active_escalation=escalated)
    if assigned_to_id is not None:
        queryset = queryset.filter(assigned_to_id=assigned_to_id)
    if patient_id is not None:
        queryset = queryset.filter(appointment__patient_id=patient_id)
    return queryset
