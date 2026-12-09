"""Per-user read state for the notification bell."""

from django.contrib.auth.models import AnonymousUser

from apps.accounts.models import User
from apps.notifications.models import Notification, NotificationRead
from apps.notifications.selectors import notification_feed


def mark_notification_read(notification: Notification, *, user: User) -> None:
    NotificationRead.objects.bulk_create(
        [NotificationRead(user=user, notification=notification)],
        ignore_conflicts=True,
    )


def mark_all_read(user: User | AnonymousUser) -> None:
    """Marks every unread item the user can see. Feed is capped at 7 days."""
    ids = notification_feed(user).filter(is_read=False).values_list("pk", flat=True)
    NotificationRead.objects.bulk_create(
        [NotificationRead(user=user, notification_id=pk) for pk in ids],
        ignore_conflicts=True,
    )
