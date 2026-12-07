from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.health_centers.models import HealthCenter
from apps.notifications.defaults import DEFAULT_TEMPLATES
from apps.notifications.rendering import render_text, unknown_placeholders


class NotificationSettingsApiTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.center = HealthCenter.objects.create(
            name="A", barangay="B", municipality="C", province="D"
        )
        cls.other = HealthCenter.objects.create(
            name="E", barangay="F", municipality="G", province="H"
        )
        cls.sysadmin = cls.make_user("sys", User.Role.SYSTEM_ADMIN, None)
        cls.admin = cls.make_user("adm", User.Role.HEALTH_CENTER_ADMIN, cls.center)
        cls.nurse = cls.make_user("nur", User.Role.NURSE_MIDWIFE, cls.center)

    @staticmethod
    def make_user(username, role, center):
        return User.objects.create_user(
            username=username,
            email=f"{username}@example.com",
            password="x-Strong-pass-123",
            role=role,
            health_center=center,
        )

    def template_url(self, channel="sms"):
        return reverse(
            "notifications:template-detail", args=["booking_notice", channel, "en"]
        )

    def booking_sms(self, query=""):
        response = self.client.get(reverse("notifications:template-list") + query)
        return next(
            item
            for item in response.data
            if (item["kind"], item["channel"], item["language"])
            == ("booking_notice", "sms", "en")
        )

    def test_nurse_forbidden(self):
        self.client.force_authenticate(self.nurse)
        for name in ("notifications:settings", "notifications:template-list"):
            response = self.client.get(reverse(name))
            self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_center_admin_cannot_touch_other_center(self):
        self.client.force_authenticate(self.admin)
        response = self.client.get(
            f"{reverse('notifications:settings')}?health_center={self.other.pk}"
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_template_resolution_and_revert(self):
        self.client.force_authenticate(self.sysadmin)
        self.assertEqual(self.booking_sms()["source"], "default")
        self.client.put(self.template_url(), {"body": "Global {date}"})

        self.client.force_authenticate(self.admin)
        self.assertEqual(self.booking_sms()["source"], "global")
        self.client.put(self.template_url(), {"body": "Center {date}"})
        self.assertEqual(self.booking_sms()["body"], "Center {date}")

        response = self.client.delete(self.template_url())
        self.assertEqual(response.data["body"], "Global {date}")

    def test_template_validation(self):
        self.client.force_authenticate(self.admin)
        response = self.client.put(self.template_url(), {"body": "{password}"})
        self.assertIn("body", response.data)
        response = self.client.put(self.template_url("email"), {"body": "Hi"})
        self.assertIn("subject", response.data)

    def test_settings_override_and_revert(self):
        url = reverse("notifications:settings")
        self.client.force_authenticate(self.sysadmin)
        self.client.patch(url, {"first_reminder_hours": 72})

        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.get(url).data["source"], "global")
        response = self.client.patch(url, {"booking_notice_enabled": False})
        self.assertEqual(response.data["source"], "center")
        self.assertEqual(response.data["first_reminder_hours"], 72)
        self.assertEqual(self.client.delete(url).data["source"], "global")

    def test_settings_validation(self):
        self.client.force_authenticate(self.admin)
        url = reverse("notifications:settings")
        for payload in (
            {"first_reminder_hours": 12},
            {"send_window_end": "07:00"},
            {"first_reminder_hours": 500},
        ):
            response = self.client.patch(url, payload)
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


class RenderingTests(APITestCase):
    def test_render_and_defaults(self):
        self.assertEqual(render_text("Hi {first_name}", {"first_name": "Ana"}), "Hi Ana")
        for wording in DEFAULT_TEMPLATES.values():
            self.assertEqual(unknown_placeholders(wording.subject + wording.body), [])
