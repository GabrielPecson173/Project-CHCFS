from datetime import date

from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase

from apps.accounts.models import User
from apps.health_centers.models import HealthCenter
from apps.notifications.models import Conversation, ConversationTransfer, SmsLine
from apps.notifications.ownership import (
    REASON_MAX_LENGTH,
    release_stranded_conversation,
)
from apps.notifications.selectors import stranded_conversations
from apps.patients.models import Patient


class StrandedConversationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.center = HealthCenter.objects.create(
            name="Stranded A", barangay="B", municipality="M", province="P"
        )
        cls.other_center = HealthCenter.objects.create(
            name="Stranded B", barangay="B", municipality="M", province="P"
        )
        cls.sysadmin = cls.make_user("str_sys", User.Role.SYSTEM_ADMIN, None)
        cls.admin = cls.make_user("str_admin", User.Role.HEALTH_CENTER_ADMIN)
        cls.other_admin = cls.make_user(
            "str_other_admin", User.Role.HEALTH_CENTER_ADMIN, cls.other_center
        )
        cls.nurse = cls.make_user("str_nurse", User.Role.NURSE_MIDWIFE)
        cls.bhw = cls.make_user("str_bhw", User.Role.BHW)
        cls.other_bhw = cls.make_user("str_other_bhw", User.Role.BHW)
        cls.patient = Patient.objects.create(
            health_center=cls.center,
            number=1,
            first_name="Test",
            last_name="Patient",
            date_of_birth=date(1990, 1, 1),
            contact_number="09171234567",
            assigned_bhw=cls.bhw,
        )
        cls.line = SmsLine.objects.create(key="stranded-line")
        cls.phone_count = 0

    @classmethod
    def make_user(cls, username, role, center=...):
        return User.objects.create_user(
            username=username,
            email=f"{username}@example.com",
            password="x",
            role=role,
            health_center=cls.center if center is ... else center,
        )

    def make_conversation(self, *, owner=None, patient=None):
        type(self).phone_count += 1
        return Conversation.objects.create(
            line=self.line,
            contact_phone=f"+63917000{self.phone_count:04d}",
            health_center=self.center,
            patient=patient,
            assigned_to=owner,
        )

    def test_inactive_owner_is_stranded(self):
        owner = self.make_user("str_gone", User.Role.NURSE_MIDWIFE)
        row = self.make_conversation(owner=owner)
        owner.is_active = False
        owner.save(update_fields=["is_active"])
        self.assertIn(row, stranded_conversations(self.admin))

    def test_bhw_without_patient_link_is_stranded(self):
        row = self.make_conversation(owner=self.other_bhw, patient=self.patient)
        no_patient = self.make_conversation(owner=self.bhw)
        self.assertEqual(
            set(stranded_conversations(self.admin)), {row, no_patient}
        )

    def test_healthy_and_unowned_are_not_stranded(self):
        self.make_conversation(owner=self.nurse)
        self.make_conversation(owner=self.bhw, patient=self.patient)
        self.make_conversation()
        self.assertFalse(stranded_conversations(self.admin).exists())

    def test_only_own_center_admin_lists_stranded(self):
        self.make_conversation(owner=self.other_bhw, patient=self.patient)
        for user in (self.nurse, self.bhw, self.sysadmin, self.other_admin):
            with self.subTest(user=user.username):
                self.assertFalse(stranded_conversations(user).exists())

    def test_admin_releases_with_history(self):
        row = self.make_conversation(owner=self.other_bhw, patient=self.patient)
        transfer = release_stranded_conversation(
            row, actor=self.admin, reason=" BHW changed "
        )
        row.refresh_from_db()
        self.assertIsNone(row.assigned_to)
        self.assertEqual(transfer.from_user, self.other_bhw)
        self.assertIsNone(transfer.to_user)
        self.assertEqual(transfer.transferred_by, self.admin)
        self.assertEqual(transfer.reason, "BHW changed")

    def test_healthy_cannot_be_released(self):
        row = self.make_conversation(owner=self.nurse)
        with self.assertRaises(ValidationError):
            release_stranded_conversation(row, actor=self.admin, reason="Take")
        row.refresh_from_db()
        self.assertEqual(row.assigned_to, self.nurse)

    def test_released_twice_is_rejected(self):
        row = self.make_conversation(owner=self.other_bhw, patient=self.patient)
        release_stranded_conversation(row, actor=self.admin, reason="First")
        with self.assertRaises(ValidationError):
            release_stranded_conversation(row, actor=self.admin, reason="Second")
        self.assertEqual(ConversationTransfer.objects.count(), 1)

    def test_others_cannot_release(self):
        row = self.make_conversation(owner=self.other_bhw, patient=self.patient)
        for actor in (self.nurse, self.bhw, self.sysadmin, self.other_admin):
            with self.subTest(actor=actor.username):
                with self.assertRaises(PermissionDenied):
                    release_stranded_conversation(row, actor=actor, reason="Take")
        row.refresh_from_db()
        self.assertEqual(row.assigned_to, self.other_bhw)
        self.assertFalse(ConversationTransfer.objects.exists())

    def test_bad_reason_changes_nothing(self):
        row = self.make_conversation(owner=self.other_bhw, patient=self.patient)
        for reason in ("  ", "x" * (REASON_MAX_LENGTH + 1)):
            with self.subTest(reason=reason[:20]):
                with self.assertRaises(ValidationError):
                    release_stranded_conversation(
                        row, actor=self.admin, reason=reason
                    )
        row.refresh_from_db()
        self.assertEqual(row.assigned_to, self.other_bhw)
        self.assertFalse(ConversationTransfer.objects.exists())
