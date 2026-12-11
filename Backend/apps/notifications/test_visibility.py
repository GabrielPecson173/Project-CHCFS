from datetime import date

from django.test import TestCase

from apps.accounts.models import User
from apps.health_centers.models import HealthCenter
from apps.notifications.models import Conversation, SmsLine
from apps.notifications.selectors import visible_conversations
from apps.patients.models import Patient


class ConversationVisibilityTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.center_a = HealthCenter.objects.create(
            name="Visibility A", barangay="B", municipality="M", province="P"
        )
        cls.center_b = HealthCenter.objects.create(
            name="Visibility B", barangay="B", municipality="M", province="P"
        )
        cls.admin = User.objects.create_user(
            username="visibility_sys",
            email="sys@example.com",
            password="x",
            role=User.Role.SYSTEM_ADMIN,
        )
        cls.center_admin = User.objects.create_user(
            username="visibility_admin",
            email="admin@example.com",
            password="x",
            role=User.Role.HEALTH_CENTER_ADMIN,
            health_center=cls.center_a,
        )
        cls.nurse_a = User.objects.create_user(
            username="visibility_nurse_a",
            email="nurse-a@example.com",
            password="x",
            role=User.Role.NURSE_MIDWIFE,
            health_center=cls.center_a,
        )
        cls.nurse_b = User.objects.create_user(
            username="visibility_nurse_b",
            email="nurse-b@example.com",
            password="x",
            role=User.Role.NURSE_MIDWIFE,
            health_center=cls.center_a,
        )
        cls.bhw = User.objects.create_user(
            username="visibility_bhw",
            email="bhw@example.com",
            password="x",
            role=User.Role.BHW,
            health_center=cls.center_a,
        )
        cls.other_bhw = User.objects.create_user(
            username="visibility_other_bhw",
            email="other-bhw@example.com",
            password="x",
            role=User.Role.BHW,
            health_center=cls.center_a,
        )
        cls.patient = Patient.objects.create(
            health_center=cls.center_a,
            number=1,
            first_name="Assigned",
            last_name="Patient",
            date_of_birth=date(1990, 1, 1),
            contact_number="09171234567",
            assigned_bhw=cls.bhw,
        )
        cls.other_patient = Patient.objects.create(
            health_center=cls.center_a,
            number=2,
            first_name="Other",
            last_name="Patient",
            date_of_birth=date(1990, 1, 1),
            contact_number="09179876543",
            assigned_bhw=cls.other_bhw,
        )
        cls.line = SmsLine.objects.create(key="visibility-line", provider="smsgate")
        cls.owned_a = cls.make_conversation(
            "09170000001", cls.center_a, cls.patient, cls.nurse_a
        )
        cls.owned_b = cls.make_conversation(
            "09170000002", cls.center_a, cls.patient, cls.nurse_b
        )
        cls.unassigned = cls.make_conversation(
            "09170000003", cls.center_a, cls.patient, None
        )
        cls.bhw_owned = cls.make_conversation(
            "09170000004", cls.center_a, cls.patient, cls.bhw
        )
        cls.stranded_bhw = cls.make_conversation(
            "09170000005", cls.center_a, cls.other_patient, cls.bhw
        )
        cls.unrouted = cls.make_conversation(
            "09170000006", None, None, None
        )
        cls.other_center = cls.make_conversation(
            "09170000007", cls.center_b, None, None
        )

    @classmethod
    def make_conversation(cls, phone, center, patient, owner):
        return Conversation.objects.create(
            line=cls.line,
            channel=Conversation.Channel.SMS,
            contact_phone=phone,
            health_center=center,
            patient=patient,
            assigned_to=owner,
        )

    def ids(self, user):
        return set(visible_conversations(user).values_list("id", flat=True))

    def test_nurse_sees_only_owned_center_conversations(self):
        self.assertEqual(self.ids(self.nurse_a), {self.owned_a.pk})

    def test_bhw_sees_only_owned_assigned_patient_conversations(self):
        self.assertEqual(self.ids(self.bhw), {self.bhw_owned.pk})

    def test_center_admin_sees_unassigned_own_and_stranded(self):
        self.assertEqual(
            self.ids(self.center_admin),
            {self.unassigned.pk, self.stranded_bhw.pk},
        )

    def test_system_admin_sees_only_unrouted_conversations(self):
        self.assertEqual(self.ids(self.admin), {self.unrouted.pk})

    def test_inactive_owner_is_stranded_for_center_admin(self):
        self.nurse_b.is_active = False
        self.nurse_b.save(update_fields=["is_active"])
        self.assertIn(self.owned_b.pk, self.ids(self.center_admin))
