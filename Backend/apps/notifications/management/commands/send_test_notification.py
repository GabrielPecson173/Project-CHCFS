import uuid

from django.core.management.base import BaseCommand, CommandError

from apps.notifications.providers import ProviderError, send_email, send_sms

TEST_BODY = "CHCFS test message. You can ignore this."


class Command(BaseCommand):
    help = "Send one test SMS or email through the configured provider."

    def add_arguments(self, parser):
        parser.add_argument("--channel", choices=["sms", "email"], required=True)
        parser.add_argument("--to", required=True, help="Mobile number or email address.")

    def handle(self, *args, channel: str, to: str, **options):
        # Unique per run. SMSGate rejects a reused message id with HTTP 409.
        reference = f"chcfs-test-{uuid.uuid4().hex}"
        try:
            if channel == "sms":
                result = send_sms(to=to, body=TEST_BODY, reference=reference)
            else:
                result = send_email(
                    to=to, subject="CHCFS test", body=TEST_BODY, reference=reference
                )
        except ProviderError as error:
            kind = "retryable" if error.retryable else "permanent"
            raise CommandError(f"{error} ({kind})") from error
        self.stdout.write(
            self.style.SUCCESS(f"Sent via {result.provider}. id={result.provider_message_id}")
        )
