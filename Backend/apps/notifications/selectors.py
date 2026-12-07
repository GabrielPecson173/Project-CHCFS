from dataclasses import dataclass
from datetime import datetime

from django.db.models import Q

from apps.health_centers.models import HealthCenter
from apps.notifications.defaults import DEFAULT_TEMPLATES
from apps.notifications.models import MessageTemplate, SystemSettings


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
