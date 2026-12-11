from datetime import date

from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase

from apps.accounts.models import User
from apps.health_centers.models import HealthCenter
from apps.notifications.models import (
    Conversation,
    ConversationReview,
    ConversationTransfer,
    SmsLine,
)
from apps.notifications.ownership import (
    REASON_MAX_LENGTH,
    REVIEW_REASON_MAX_LENGTH,
    assign_conversation,
    review_conversation,
    transfer_conversation,
    unassign_conversation,
)
from apps.patients.models import Patient


class ConversationOwnershipTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.center = HealthCenter.objects.create(
            name="Owner A", barangay="B", municipality="M", province="P"
        )
        cls.other_center = HealthCenter.objects.create(
            name="Owner B", barangay="B", municipality="M", province="P"
        )
        cls.sysadmin = cls.make_user("own_sys", User.Role.SYSTEM_ADMIN, None)
        cls.admin = cls.make_user("own_admin", User.Role.HEALTH_CENTER_ADMIN)
        cls.nurse = cls.make_user("own_nurse", User.Role.NURSE_MIDWIFE)
        cls.nurse_two = cls.make_user("own_nurse_two", User.Role.NURSE_MIDWIFE)
        cls.bhw = cls.make_user("own_bhw", User.Role.BHW)
        cls.other_bhw = cls.make_user("own_other_bhw", User.Role.BHW)
        cls.outsider = cls.make_user(
            "own_outsider", User.Role.NURSE_MIDWIFE, cls.other_center
        )
        cls.patient = Patient.objects.create(
            health_center=cls.center,
            number=1,
            first_name="Test",
            last_name="Patient",
            date_of_birth=date(1990, 1, 1),
            contact_number="09171234567",
            assigned_bhw=cls.bhw,
        )
        cls.line = SmsLine.objects.create(key="owner-line")

    @classmethod
    def make_user(cls, username, role, center=...):
        return User.objects.create_user(
            username=username,
            email=f"{username}@example.com",
            password="x",
            role=role,
            health_center=cls.center if center is ... else center,
        )

    def make_conversation(self, *, owner=None, patient=None, center=...):
        return Conversation.objects.create(
            line=self.line,
            contact_phone="+639170000001",
            health_center=self.center if center is ... else center,
            patient=patient,
            assigned_to=owner,
        )

    def test_admin_assigns_unassigned(self):
        conversation, changed = assign_conversation(
            self.make_conversation(), assignee=self.nurse, actor=self.admin
        )
        self.assertTrue(changed)
        self.assertEqual(conversation.assigned_to, self.nurse)

    def test_assign_cannot_replace_owner(self):
        row = self.make_conversation(owner=self.other_bhw, patient=self.patient)
        with self.assertRaises(ValidationError):
            assign_conversation(row, assignee=self.bhw, actor=self.admin)

    def test_admin_cannot_take_healthy_owned_conversation(self):
        row = self.make_conversation(owner=self.nurse)
        with self.assertRaises(PermissionDenied):
            assign_conversation(row, assignee=self.nurse_two, actor=self.admin)

    def test_nurse_cannot_assign(self):
        row = self.make_conversation(owner=self.nurse)
        with self.assertRaises(PermissionDenied):
            assign_conversation(row, assignee=self.nurse_two, actor=self.nurse)

    def test_other_center_assignee_rejected(self):
        with self.assertRaises(ValidationError):
            assign_conversation(
                self.make_conversation(), assignee=self.outsider, actor=self.admin
            )

    def test_unassigned_bhw_rejected(self):
        row = self.make_conversation(patient=self.patient)
        with self.assertRaises(ValidationError):
            assign_conversation(row, assignee=self.other_bhw, actor=self.admin)

    def test_inactive_assignee_rejected(self):
        self.nurse.is_active = False
        self.nurse.save(update_fields=["is_active"])
        with self.assertRaises(ValidationError):
            assign_conversation(
                self.make_conversation(), assignee=self.nurse, actor=self.admin
            )

    def test_system_admin_cannot_give_owner_to_unrouted(self):
        row = self.make_conversation(center=None)
        with self.assertRaises(PermissionDenied):
            assign_conversation(row, assignee=self.nurse, actor=self.sysadmin)

    def test_owner_releases_own(self):
        conversation, changed = unassign_conversation(
            self.make_conversation(owner=self.nurse), actor=self.nurse
        )
        self.assertTrue(changed)
        self.assertIsNone(conversation.assigned_to)

    def test_other_staff_cannot_unassign(self):
        row = self.make_conversation(owner=self.nurse)
        with self.assertRaises(PermissionDenied):
            unassign_conversation(row, actor=self.nurse_two)

    def test_unassign_twice_is_no_change(self):
        _, changed = unassign_conversation(self.make_conversation(), actor=self.admin)
        self.assertFalse(changed)

    def test_owner_transfers_with_history(self):
        row = self.make_conversation(owner=self.nurse)
        transfer = transfer_conversation(
            row, to_user=self.nurse_two, actor=self.nurse, reason=" Shift change "
        )
        row.refresh_from_db()
        self.assertEqual(row.assigned_to, self.nurse_two)
        self.assertEqual(transfer.from_user, self.nurse)
        self.assertEqual(transfer.to_user, self.nurse_two)
        self.assertEqual(transfer.transferred_by, self.nurse)
        self.assertEqual(transfer.reason, "Shift change")

    def test_admin_transfers_stranded(self):
        row = self.make_conversation(owner=self.other_bhw, patient=self.patient)
        transfer = transfer_conversation(
            row, to_user=self.bhw, actor=self.admin, reason="BHW changed"
        )
        self.assertEqual(transfer.conversation.assigned_to, self.bhw)
        self.assertEqual(transfer.transferred_by, self.admin)

    def test_other_staff_cannot_transfer(self):
        row = self.make_conversation(owner=self.nurse)
        with self.assertRaises(PermissionDenied):
            transfer_conversation(
                row, to_user=self.nurse_two, actor=self.nurse_two, reason="Mine"
            )

    def test_bad_transfers_change_nothing(self):
        row = self.make_conversation(owner=self.nurse)
        cases = (
            (self.nurse_two, "  "),
            (self.nurse_two, "x" * (REASON_MAX_LENGTH + 1)),
            (self.nurse, "Same owner"),
            (self.outsider, "Other center"),
            (self.bhw, "No patient"),
        )
        for to_user, reason in cases:
            with self.subTest(to_user=to_user.username, reason=reason[:20]):
                with self.assertRaises(ValidationError):
                    transfer_conversation(
                        row, to_user=to_user, actor=self.nurse, reason=reason
                    )
        row.refresh_from_db()
        self.assertEqual(row.assigned_to, self.nurse)
        self.assertFalse(ConversationTransfer.objects.exists())

    def test_unowned_cannot_be_transferred(self):
        with self.assertRaises(ValidationError):
            transfer_conversation(
                self.make_conversation(),
                to_user=self.nurse,
                actor=self.admin,
                reason="Start",
            )

    def test_admin_reviews_owned_conversation(self):
        row = self.make_conversation(owner=self.nurse)
        review = review_conversation(row, actor=self.admin, reason=" Complaint ")
        self.assertEqual(review.reviewer, self.admin)
        self.assertEqual(review.conversation, row)
        self.assertEqual(review.reason, "Complaint")
        row.refresh_from_db()
        self.assertEqual(row.assigned_to, self.nurse)

    def test_review_twice_keeps_both_records(self):
        row = self.make_conversation(owner=self.nurse)
        review_conversation(row, actor=self.admin, reason="First")
        review_conversation(row, actor=self.admin, reason="Second")
        self.assertEqual(ConversationReview.objects.count(), 2)

    def test_non_admin_cannot_review(self):
        row = self.make_conversation(owner=self.nurse)
        for actor in (self.nurse, self.nurse_two, self.bhw, self.sysadmin):
            with self.subTest(actor=actor.username):
                with self.assertRaises(PermissionDenied):
                    review_conversation(row, actor=actor, reason="Look")
        self.assertFalse(ConversationReview.objects.exists())

    def test_other_center_admin_cannot_review(self):
        other_admin = self.make_user(
            "own_other_admin", User.Role.HEALTH_CENTER_ADMIN, self.other_center
        )
        row = self.make_conversation(owner=self.nurse)
        with self.assertRaises(PermissionDenied):
            review_conversation(row, actor=other_admin, reason="Look")

    def test_inactive_admin_cannot_review(self):
        self.admin.is_active = False
        self.admin.save(update_fields=["is_active"])
        with self.assertRaises(PermissionDenied):
            review_conversation(
                self.make_conversation(owner=self.nurse),
                actor=self.admin,
                reason="Look",
            )

    def test_unrouted_conversation_cannot_be_reviewed(self):
        row = self.make_conversation(center=None)
        with self.assertRaises(PermissionDenied):
            review_conversation(row, actor=self.admin, reason="Look")

    def test_bad_review_reason_creates_nothing(self):
        row = self.make_conversation(owner=self.nurse)
        for reason in ("  ", "x" * (REVIEW_REASON_MAX_LENGTH + 1)):
            with self.subTest(reason=reason[:20]):
                with self.assertRaises(ValidationError):
                    review_conversation(row, actor=self.admin, reason=reason)
        self.assertFalse(ConversationReview.objects.exists())
