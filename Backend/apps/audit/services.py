from collections.abc import Iterable

from django.db import models
from rest_framework.request import Request

from apps.audit.models import AuditLog


def record(
    *,
    request: Request,
    action: AuditLog.Action,
    target: models.Model,
    changed_fields: Iterable[str] = (),
) -> AuditLog:
    """Write one audit row. Stores field names only, never values."""
    user = request.user if request.user.is_authenticated else None
    health_center = getattr(target, "health_center", None)
    return AuditLog.objects.create(
        actor=user,
        actor_username=user.get_username() if user else "",
        health_center=health_center,
        action=action,
        target_type=target._meta.label,
        target_id=str(target.pk),
        changed_fields=sorted(changed_fields),
        ip_address=request.META.get("REMOTE_ADDR") or None,
    )
