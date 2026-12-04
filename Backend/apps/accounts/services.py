from typing import Any

from django.db import IntegrityError, transaction
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.request import Request

from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.audit.services import record

UPDATABLE_FIELDS = ("first_name", "last_name", "email", "role")


def _ensure_actor(request: Request) -> None:
    user = request.user
    if not (user.is_authenticated and user.role == User.Role.SYSTEM_ADMIN):
        raise PermissionDenied()


def ensure_manageable(user: User) -> None:
    """System admin accounts are never managed through the API."""
    if user.role == User.Role.SYSTEM_ADMIN:
        raise PermissionDenied("System admin accounts cannot be managed here.")


def _lock(user: User) -> User:
    return (
        User.objects.select_related("health_center")
        .select_for_update(of=("self",))
        .get(pk=user.pk)
    )


def create_account(*, request: Request, data: dict[str, Any]) -> User:
    _ensure_actor(request)
    fields = {key: value for key, value in data.items() if key != "password"}
    if fields["role"] == User.Role.SYSTEM_ADMIN:
        raise ValidationError({"role": "System admin cannot be created here."})
    try:
        with transaction.atomic():
            user = User.objects.create_user(password=data["password"], **fields)
            record(
                request=request,
                action=AuditLog.Action.CREATE,
                target=user,
                changed_fields=[*fields, "password"],
            )
    except IntegrityError as exc:
        raise ValidationError("Username or email is already in use.") from exc
    return user


def update_account(*, request: Request, user: User, data: dict[str, Any]) -> User:
    _ensure_actor(request)
    if data.get("role") == User.Role.SYSTEM_ADMIN:
        raise ValidationError({"role": "System admin cannot be assigned here."})
    try:
        with transaction.atomic():
            locked = _lock(user)
            ensure_manageable(locked)
            changed = [
                field
                for field in UPDATABLE_FIELDS
                if field in data and getattr(locked, field) != data[field]
            ]
            if not changed:
                return locked
            for field in changed:
                setattr(locked, field, data[field])
            locked.save(update_fields=changed)
            record(
                request=request,
                action=AuditLog.Action.UPDATE,
                target=locked,
                changed_fields=changed,
            )
    except IntegrityError as exc:
        raise ValidationError("Username or email is already in use.") from exc
    return locked


def deactivate_account(*, request: Request, user: User) -> User:
    _ensure_actor(request)
    if user.pk == request.user.pk:
        raise ValidationError("You cannot deactivate your own account.")
    with transaction.atomic():
        locked = _lock(user)
        ensure_manageable(locked)
        if not locked.is_active:
            raise ValidationError("Account is already inactive.")
        locked.is_active = False
        locked.save(update_fields=["is_active"])
        record(
            request=request,
            action=AuditLog.Action.DEACTIVATE,
            target=locked,
            changed_fields=["is_active"],
        )
    return locked


def reactivate_account(*, request: Request, user: User) -> User:
    _ensure_actor(request)
    with transaction.atomic():
        locked = _lock(user)
        ensure_manageable(locked)
        if locked.is_active:
            raise ValidationError("Account is already active.")
        if locked.health_center is None or not locked.health_center.is_active:
            raise ValidationError("Health center is inactive.")
        locked.is_active = True
        locked.save(update_fields=["is_active"])
        record(
            request=request,
            action=AuditLog.Action.UPDATE,
            target=locked,
            changed_fields=["is_active"],
        )
    return locked


def reset_account_password(*, request: Request, user: User, password: str) -> None:
    _ensure_actor(request)
    if user.pk == request.user.pk:
        raise ValidationError("You cannot reset your own password here.")
    with transaction.atomic():
        locked = _lock(user)
        ensure_manageable(locked)
        locked.set_password(password)
        locked.save(update_fields=["password"])
        record(
            request=request,
            action=AuditLog.Action.UPDATE,
            target=locked,
            changed_fields=["password"],
        )
