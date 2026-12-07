from io import StringIO
from unittest.mock import patch

from django.core.management import CommandError, call_command
from django.test import SimpleTestCase

from apps.notifications.management.commands.send_test_notification import Command
from apps.notifications.providers import ProviderError, SendResult

COMMAND = "apps.notifications.management.commands.send_test_notification"


class SendTestNotificationTests(SimpleTestCase):
    def run_command(self, *args: str) -> None:
        call_command(Command(), *args, stdout=StringIO())

    def test_sms_reference_unique_per_run(self):
        with patch(
            f"{COMMAND}.send_sms",
            return_value=SendResult(provider="smsgate", provider_message_id="x"),
        ) as send:
            self.run_command("--channel", "sms", "--to", "09171234567")
            self.run_command("--channel", "sms", "--to", "09171234567")

        first, second = (call.kwargs["reference"] for call in send.call_args_list)
        self.assertNotEqual(first, second)
        self.assertTrue(first.startswith("chcfs-test-"))
        self.assertTrue(second.startswith("chcfs-test-"))

    def test_email_reference_unique_per_run(self):
        with patch(
            f"{COMMAND}.send_email",
            return_value=SendResult(provider="brevo", provider_message_id="x"),
        ) as send:
            self.run_command("--channel", "email", "--to", "a@example.com")
            self.run_command("--channel", "email", "--to", "a@example.com")

        first, second = (call.kwargs["reference"] for call in send.call_args_list)
        self.assertNotEqual(first, second)

    def test_provider_error_becomes_command_error(self):
        error = ProviderError("boom", retryable=True)
        with patch(f"{COMMAND}.send_sms", side_effect=error):
            with self.assertRaisesMessage(CommandError, "boom (retryable)"):
                self.run_command("--channel", "sms", "--to", "09171234567")
