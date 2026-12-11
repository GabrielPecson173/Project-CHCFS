from dataclasses import dataclass
from datetime import datetime, timedelta

from django.contrib.auth.models import AnonymousUser
from django.db.models import Exists, F, OuterRef, Q, QuerySet
from django.utils import timezone

from apps.accounts.models import User
from apps.accounts.selectors import scope_to_health_center
from apps.health_centers.models import HealthCenter
from apps.notifications.defaults import DEFAULT_TEMPLATES
from apps.notifications.models import (
    Conversation,
    InboundMessage,
    MessageTemplate,
    Notification,
    NotificationRead,
    SystemSettings,
)
from apps.patients.models import Patient

FAILED_ALERT_AGE = timedelta(days=7)
# Older notifications count as read. Keeps the unread badge bounded.
UNREAD_WINDOW = timedelta(days=7)


@dataclass(frozen=True, slots=True)
class EffectiveTemplate:
    kind: str
    channel: str
    language: str
    subject: str
    body: str
    # "center" | "global" | "default"
    source: str
    updated_at: datetime | None = None


def _source(health_center_id: int | None) -> str:
    return "global" if health_center_id is None else "center"


def _scope_filter(health_center: HealthCenter | None) -> Q:
    condition = Q(health_center__isnull=True)
    if health_center is not None:
        condition |= Q(health_center=health_center)
    return condition


def template_list(health_center: HealthCenter | None) -> list[EffectiveTemplate]:
    """Every kind, channel and language. Center beats global beats built-in."""
    rows = MessageTemplate.objects.filter(_scope_filter(health_center))
    saved: dict[tuple[str, str, str], MessageTemplate] = {}
    # Global first so center rows overwrite.
    for row in sorted(rows, key=lambda item: item.health_center_id is not None):
        saved[(row.kind, row.channel, row.language)] = row

    result = []
    for key, wording in DEFAULT_TEMPLATES.items():
        row = saved.get(key)
        kind, channel, language = key
        result.append(
            EffectiveTemplate(
                kind=kind,
                channel=channel,
                language=language,
                subject=row.subject if row else wording.subject,
                body=row.body if row else wording.body,
                source=_source(row.health_center_id) if row else "default",
                updated_at=row.updated_at if row else None,
            )
        )
    return result


def get_template(
    health_center: HealthCenter | None, *, kind: str, channel: str, language: str
) -> EffectiveTemplate:
    return next(
        item
        for item in template_list(health_center)
        if (item.kind, item.channel, item.language) == (kind, channel, language)
    )


def get_settings(health_center: HealthCenter | None) -> tuple[SystemSettings, str]:
    """Effective settings and their source. May return an unsaved default."""
    if health_center is not None:
        row = SystemSettings.objects.filter(health_center=health_center).first()
        if row is not None:
            return row, "center"
    row = SystemSettings.objects.filter(health_center__isnull=True).first()
    if row is not None:
        return row, "global"
    return SystemSettings(), "default"


def notification_list(
    user: User | AnonymousUser,
    *,
    status: str = "",
    channel: str = "",
    kind: str = "",
    search: str = "",
) -> QuerySet[Notification]:
    """Scoped history. BHW users only see their assigned patients."""
    queryset = scope_to_health_center(
        Notification.objects.select_related("health_center", "patient", "sent_by"),
        user,
    )
    if getattr(user, "role", None) == User.Role.BHW:
        queryset = queryset.filter(patient__assigned_bhw=user)
    if status:
        queryset = queryset.filter(status=status)
    if channel:
        queryset = queryset.filter(channel=channel)
    if kind:
        queryset = queryset.filter(kind=kind)
    if term := search.strip():
        queryset = queryset.filter(
            Q(recipient_name__icontains=term) | Q(recipient__icontains=term)
        )
    return queryset


def notification_feed(user: User | AnonymousUser) -> QuerySet[Notification]:
    """Scoped history with a per-user is_read flag."""
    cutoff = timezone.now() - UNREAD_WINDOW
    return notification_list(user).annotate(
        is_read=Q(created_at__lt=cutoff)
        | Exists(
            NotificationRead.objects.filter(
                notification=OuterRef("pk"), user=user
            )
        )
    )


def unread_notification_count(user: User | AnonymousUser) -> int:
    return notification_feed(user).filter(is_read=False).count()


def recent_failure_count(user: User | AnonymousUser) -> int:
    since = timezone.now() - FAILED_ALERT_AGE
    return (
        notification_list(user, status=Notification.Status.FAILED)
        .filter(failed_at__gte=since)
        .count()
    )


def visible_conversations(user: User | AnonymousUser) -> QuerySet[Conversation]:
    """Conversations this staff member may access without a review grant."""
    queryset = Conversation.objects.select_related(
        "health_center", "line", "patient", "assigned_to", "created_by"
    )
    if not user.is_authenticated or not user.is_active:
        return queryset.none()

    role = getattr(user, "role", None)
    if role == User.Role.SYSTEM_ADMIN:
        return queryset.filter(health_center__isnull=True)
    if user.health_center_id is None:
        return queryset.none()
    if role == User.Role.NURSE_MIDWIFE:
        return queryset.filter(
            health_center_id=user.health_center_id,
            assigned_to=user,
        )
    if role == User.Role.BHW:
        return queryset.filter(
            health_center_id=user.health_center_id,
            assigned_to=user,
            patient__assigned_bhw=user,
        )
    if role == User.Role.HEALTH_CENTER_ADMIN:
        return queryset.filter(health_center_id=user.health_center_id).filter(
            Q(assigned_to__isnull=True) | Q(assigned_to=user) | _stranded_q()
        )
    return queryset.none()


def _stranded_q() -> Q:
    """Owner is inactive, or a BHW owner no longer assigned to the linked patient."""
    return Q(assigned_to__is_active=False) | (
        Q(assigned_to__role=User.Role.BHW)
        & (Q(patient__isnull=True) | ~Q(patient__assigned_bhw=F("assigned_to")))
    )


def stranded_conversations(user: User | AnonymousUser) -> QuerySet[Conversation]:
    """Stranded conversations in the admin's own center. Health center admin only."""
    queryset = Conversation.objects.select_related(
        "health_center", "line", "patient", "assigned_to", "created_by"
    )
    if (
        not user.is_authenticated
        or not user.is_active
        or getattr(user, "role", None) != User.Role.HEALTH_CENTER_ADMIN
        or user.health_center_id is None
    ):
        return queryset.none()
    return queryset.filter(health_center_id=user.health_center_id).filter(
        _stranded_q()
    )


def inbox_list(
    user: User | AnonymousUser,
    *,
    unread: bool | None = None,
    search: str = "",
) -> QuerySet[InboundMessage]:
    """Legacy inbox rows restricted to visible conversation ownership."""
    queryset = InboundMessage.objects.select_related(
        "health_center", "patient", "patient__preference", "conversation"
    )
    # The legacy serializer contains message bodies. Sysadmins get metadata only
    # through the dedicated conversation serializer introduced in the API stage.
    if getattr(user, "role", None) == User.Role.SYSTEM_ADMIN:
        return queryset.none()
    queryset = queryset.filter(conversation__in=visible_conversations(user))
    if unread is not None:
        queryset = queryset.filter(read_at__isnull=unread)
    if term := search.strip():
        queryset = queryset.filter(
            Q(phone__icontains=term)
            | Q(body__icontains=term)
            | Q(patient__first_name__icontains=term)
            | Q(patient__last_name__icontains=term)
        )
    return queryset


def messageable_patients(user: User | AnonymousUser) -> QuerySet[Patient]:
    """Active patients this user may message. BHW users: assigned patients only."""
    queryset = scope_to_health_center(
        Patient.objects.select_related("health_center"), user
    ).filter(is_active=True)
    if getattr(user, "role", None) == User.Role.BHW:
        queryset = queryset.filter(assigned_bhw=user)
    return queryset
