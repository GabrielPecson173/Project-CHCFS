"""Notification worker loop. Shared by the management command and runserver."""

import sys
import threading
import time
from collections.abc import Callable
import logging

from django.db import close_old_connections, connections

from apps.notifications.queue import run_once
from apps.notifications.scheduling import schedule_reminders

logger = logging.getLogger(__name__)

# Seconds between reminder checks.
SCHEDULE_EVERY = 60.0
# Seconds runserver waits before the background worker touches the database.
STARTUP_DELAY = 3.0

_started = threading.Event()


def _print(message: str) -> None:
    print(f"[notifications] {message}", file=sys.stdout, flush=True)


def run_worker(
    stop: threading.Event,
    *,
    interval: float,
    batch: int,
    once: bool = False,
    resilient: bool = False,
    log: Callable[[str], None] = _print,
) -> None:
    """Queue due reminders and send queued notifications until `stop` is set.

    `resilient`: log a failed pass and keep going instead of raising.
    """
    next_schedule = 0.0
    while not stop.is_set():
        busy = False
        try:
            # A single pass starts on a fresh connection. Only the long loop needs this.
            if not once:
                close_old_connections()
            if time.monotonic() >= next_schedule:
                if queued := schedule_reminders():
                    log(f"{queued} reminder(s) queued")
                next_schedule = time.monotonic() + SCHEDULE_EVERY
            if outcome := run_once(batch_size=batch):
                log(", ".join(f"{count} {name}" for name, count in outcome.items()))
                busy = True
        except Exception:
            if not resilient:
                raise
            logger.exception("Notification worker pass failed.")
        if once:
            break
        # Busy queue: go again at once. Idle or failed: wait.
        if not busy:
            stop.wait(interval)


def start_background_worker(*, interval: float = 5.0, batch: int = 20) -> None:
    """Run the worker in a daemon thread. Safe to call more than once."""
    if _started.is_set():
        return
    _started.set()
    stop = threading.Event()

    def target() -> None:
        # Let app loading, checks and migrations settle first.
        if stop.wait(STARTUP_DELAY):
            return
        _print("Worker started with runserver.")
        try:
            run_worker(stop, interval=interval, batch=batch, resilient=True)
        finally:
            connections.close_all()

    threading.Thread(target=target, name="notification-worker", daemon=True).start()
