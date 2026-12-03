from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.appointments.test_api import AppointmentApiTestCase
from apps.follow_ups.models import ContactAttempt, Escalation, FollowUp

Outcome = ContactAttempt.Outcome


class FollowUpModelTests(AppointmentApiTestCase):
    def setUp(self) -> None:
        self.follow_up = FollowUp.objects.create(
            appointment=self.appointment_a,
            health_center=self.center_a,
            assigned_to=self.nurse_a,
        )

    def attempt(self, **overrides) -> ContactAttempt:
        return ContactAttempt.objects.create(
            **{
                "follow_up": self.follow_up,
                "channel": ContactAttempt.Channel.CALL,
                "outcome": Outcome.NO_ANSWER,
                "staff": self.nurse_a,
            }
            | overrides
        )

    def escalate(self, user=None) -> Escalation:
        return Escalation.objects.create(
            follow_up=self.follow_up, flagged_by=user or self.nurse_a, reason="x"
        )

    def test_attempts_numbered_and_limited(self) -> None:
        self.assertEqual([self.attempt().attempt_number for _ in range(3)], [1, 2, 3])
        with self.assertRaises(ValidationError):
            self.attempt()

    def test_attempts_append_only(self) -> None:
        attempt = self.attempt()
        for action in (
            attempt.save,
            attempt.delete,
            lambda: ContactAttempt.objects.update(notes="x"),
            lambda: ContactAttempt.objects.all().delete(),
            lambda: self.follow_up.contact_attempts.update(notes="x"),
        ):
            with self.assertRaises(ValidationError):
                action()

    def test_attempt_rejects_invalid(self) -> None:
        for overrides in (
            {"staff": self.nurse_b},
            {"staff": self.sysadmin},
            {"attempted_at": timezone.now() + timedelta(hours=1)},
        ):
            with self.subTest(overrides=overrides), self.assertRaises(ValidationError):
                self.attempt(**overrides)
        self.attempt(staff=self.bhw_a)

    def test_center_and_assignee_consistency(self) -> None:
        for overrides in (
            {"health_center": self.center_b},
            {"assigned_to": self.nurse_b},
            {"assigned_to": self.admin_a},
        ):
            with self.subTest(overrides=overrides), self.assertRaises(ValidationError):
                FollowUp.objects.create(
                    **{
                        "appointment": self.appointment_unassigned,
                        "health_center": self.center_a,
                    }
                    | overrides
                )

    def test_bhw_unassigned_patient_rejected(self) -> None:
        other = FollowUp.objects.create(
            appointment=self.appointment_unassigned, health_center=self.center_a
        )
        with self.assertRaises(ValidationError):
            self.attempt(follow_up=other, staff=self.bhw_a)

    def test_escalation_needs_three_unsuccessful(self) -> None:
        self.attempt()
        self.attempt()
        with self.assertRaises(ValidationError):
            self.escalate()
        self.attempt()
        with self.assertRaises(ValidationError):
            self.escalate(self.bhw_a)
        self.escalate()
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.escalate()

    def test_reached_blocks_escalation(self) -> None:
        self.attempt()
        self.attempt()
        self.attempt(outcome=Outcome.REACHED)
        with self.assertRaises(ValidationError):
            self.escalate()

    def test_closure_must_be_consistent(self) -> None:
        self.follow_up.closed_at = timezone.now()
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.follow_up.save()
        self.follow_up.closure_reason = FollowUp.ClosureReason.OTHER
        self.follow_up.save()
        with self.assertRaises(ValidationError):
            self.attempt()
