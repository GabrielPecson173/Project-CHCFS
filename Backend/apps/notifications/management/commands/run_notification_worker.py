import signal
import threading
import time

from django.core.management.base import BaseCommand
from django.db import close_old_connections

from apps.notifications.queue import run_once
from apps.notifications.scheduling import schedule_reminders

# Seconds between reminder checks.
SCHEDULE_EVERY = 60.0


class Command(BaseCommand):
    help = "Queue due reminders and send queued notifications. Ctrl+C to stop."

    def add_arguments(self, parser):
        parser.add_argument(
            "--interval", type=float, default=5.0, help="Seconds to wait when idle."
        )
        parser.add_argument(
            "--batch", type=int, default=20, help="Messages per pass."
        )
        parser.add_argument(
            "--once", action="store_true", help="Run one pass and exit."
        )

    def handle(self, *args, interval: float, batch: int, once: bool, **options):
        stop = threading.Event()
        for sig in (signal.SIGINT, signal.SIGTERM):
            signal.signal(sig, lambda *_: stop.set())

        self.stdout.write("Notification worker started.")
        next_schedule = 0.0
        while not stop.is_set():
            # A single pass starts on a fresh connection. Only the long loop needs this.
            if not once:
                close_old_connections()
            if time.monotonic() >= next_schedule:
                if queued := schedule_reminders():
                    self.stdout.write(f"{queued} reminder(s) queued")
                next_schedule = time.monotonic() + SCHEDULE_EVERY
            outcome = run_once(batch_size=batch)
            if outcome:
                summary = ", ".join(f"{count} {name}" for name, count in outcome.items())
                self.stdout.write(summary)
            if once:
                break
            # Busy queue: go again at once. Idle: wait.
            if not outcome:
                stop.wait(interval)
        self.stdout.write("Notification worker stopped.")
