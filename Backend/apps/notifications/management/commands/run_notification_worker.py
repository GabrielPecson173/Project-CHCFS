import signal
import threading

from django.core.management.base import BaseCommand

from apps.notifications.worker import run_worker


class Command(BaseCommand):
    help = (
        "Queue due reminders and send queued notifications. Ctrl+C to stop. "
        "runserver already starts this worker; use this command for production."
    )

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
        run_worker(stop, interval=interval, batch=batch, once=once, log=self.stdout.write)
        self.stdout.write("Notification worker stopped.")
