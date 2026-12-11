import os
import sys

from django.apps import AppConfig


def _is_runserver_serving() -> bool:
    """True in the process that serves requests, not the autoreload parent."""
    if sys.argv[1:2] != ["runserver"]:
        return False
    return os.environ.get("RUN_MAIN") == "true" or "--noreload" in sys.argv


class NotificationsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.notifications"
    label = "notifications"

    def ready(self) -> None:
        from apps.notifications import checks  # noqa: F401

        if _is_runserver_serving():
            from apps.notifications.worker import start_background_worker

            start_background_worker()
