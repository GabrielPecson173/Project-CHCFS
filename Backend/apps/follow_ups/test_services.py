from datetime import timedelta

from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.appointments.models import Appointment
from apps.appointments.test_services import AppointmentServiceTestCase
from apps.follow_ups.models import ContactAttempt, Escalation, FollowUp
from apps.follow_ups.services import (
    assign_follow_up,
    close_follow_up,
    create_follow_up,
    escalate_follow_up,
    record_contact_attempt,
    resolve_escalation,
)
from apps.patients.models import Patient

Status = Appointment.Status
Channel = ContactAttempt.Channel
Outcome = ContactAttempt.Outcome
Reason = FollowUp.ClosureReason


class FollowUpServiceTestCase(AppointmentServiceTestCase):
    def make_follow_up(self, **extra) -> FollowUp:
        appointment = extra.pop("appointment", None) or self.make_appointment()
        return FollowUp.objects.create(
            appointment=appointment, health_center=self.center_a, **extra
        )

    def attempt(self, follow_up: FollowUp, **overrides) -> ContactAttempt:
        return record_contact_attempt(
            follow_up,
            **{
                "staff": self.nurse_a,
                "channel": Channel.CALL,
                "outcome": Outcome.NO_ANSWER,
            }
            | overrides,
        )

    def add_attempts(self, follow_up: FollowUp, count: int = 3) -> None:
        for _ in range(count):
            self.attempt(follow_up)

    def assign_patient_to_bhw(self) -> None:
        Patient.objects.filter(pk=self.patient_a.pk).update(assigned_bhw=self.bhw_a)


class CreateFollowUpTests(FollowUpServiceTestCase):
    def test_create(self) -> None:
        appointment = self.make_appointment()
        follow_up = create_follow_up(
            appointment=appointment,
            assigned_to=self.nurse_a,
            created_by=self.admin_a,
        )
        self.assertEqual(follow_up.appointment, appointment)
        self.assertEqual(follow_up.health_center, self.center_a)
        self.assertEqual(follow_up.assigned_to, self.nurse_a)
        self.assertEqual(follow_up.created_by, self.admin_a)
        self.assertIsNone(follow_up.closed_at)

    def test_eligible_statuses(self) -> None:
        for status in (Status.SCHEDULED, Status.CONFIRMED, Status.MISSED):
            with self.subTest(status=status):
                follow_up = create_follow_up(
                    appointment=self.make_appointment(status=status)
                )
                self.assertEqual(follow_up.appointment.status, status)

    def test_ineligible_statuses_rejected(self) -> None:
        for status in (Status.COMPLETED, Status.CANCELLED, Status.RESCHEDULED):
            with self.subTest(status=status):
                self.assert_field_error(
                    "appointment",
                    create_follow_up,
                    appointment=self.make_appointment(status=status),
                )
        self.assertEqual(FollowUp.objects.count(), 0)

    def test_duplicate_rejected(self) -> None:
        appointment = self.make_appointment()
        create_follow_up(appointment=appointment)
        self.assert_field_error(
            "appointment", create_follow_up, appointment=appointment
        )
        self.assertEqual(FollowUp.objects.count(), 1)

    def test_invalid_assignee_rejected(self) -> None:
        for assignee in (self.bhw_a, self.admin_a, self.nurse_b):
            with self.subTest(assignee=assignee):
                self.assert_field_error(
                    "assigned_to",
                    create_follow_up,
                    appointment=self.make_appointment(),
                    assigned_to=assignee,
                )
        self.assertEqual(FollowUp.objects.count(), 0)


class AssignFollowUpTests(FollowUpServiceTestCase):
    def test_assign_and_clear(self) -> None:
        follow_up = self.make_follow_up()
        assigned = assign_follow_up(follow_up, assigned_to=self.nurse_a)
        assigned.refresh_from_db()
        self.assertEqual(assigned.assigned_to, self.nurse_a)
        cleared = assign_follow_up(follow_up, assigned_to=None)
        cleared.refresh_from_db()
        self.assertIsNone(cleared.assigned_to)

    def test_same_assignee_is_noop(self) -> None:
        follow_up = self.make_follow_up(assigned_to=self.nurse_a)
        result = assign_follow_up(follow_up, assigned_to=self.nurse_a)
        self.assertEqual(result.assigned_to, self.nurse_a)

    def test_invalid_assignee_rejected_and_unchanged(self) -> None:
        follow_up = self.make_follow_up()
        for assignee in (self.bhw_a, self.admin_a, self.nurse_b):
            with self.subTest(assignee=assignee):
                self.assert_field_error(
                    "assigned_to", assign_follow_up, follow_up, assigned_to=assignee
                )
        follow_up.refresh_from_db()
        self.assertIsNone(follow_up.assigned_to)

    def test_closed_rejected(self) -> None:
        follow_up = self.make_follow_up()
        close_follow_up(follow_up, closed_by=self.nurse_a, reason=Reason.OTHER)
        with self.assertRaises(ValidationError):
            assign_follow_up(follow_up, assigned_to=self.nurse_a)


class RecordContactAttemptTests(FollowUpServiceTestCase):
    def test_numbered_and_limited(self) -> None:
        follow_up = self.make_follow_up()
        numbers = [self.attempt(follow_up).attempt_number for _ in range(3)]
        self.assertEqual(numbers, [1, 2, 3])
        with self.assertRaises(ValidationError):
            self.attempt(follow_up)
        self.assertEqual(follow_up.contact_attempts.count(), 3)

    def test_defaults_and_notes_stripped(self) -> None:
        attempt = self.attempt(self.make_follow_up(), notes="  Phone off.  ")
        self.assertEqual(attempt.notes, "Phone off.")
        self.assertLessEqual(attempt.attempted_at, timezone.now())

    def test_explicit_attempted_at(self) -> None:
        when = timezone.now() - timedelta(hours=2)
        attempt = self.attempt(self.make_follow_up(), attempted_at=when)
        self.assertEqual(attempt.attempted_at, when)

    def test_future_attempted_at_rejected(self) -> None:
        self.assert_field_error(
            "attempted_at",
            self.attempt,
            self.make_follow_up(),
            attempted_at=timezone.now() + timedelta(hours=1),
        )

    def test_invalid_channel_and_outcome_rejected(self) -> None:
        follow_up = self.make_follow_up()
        self.assert_field_error("channel", self.attempt, follow_up, channel="pigeon")
        self.assert_field_error("outcome", self.attempt, follow_up, outcome="bogus")
        self.assertEqual(follow_up.contact_attempts.count(), 0)

    def test_rejected_attempt_does_not_use_a_number(self) -> None:
        follow_up = self.make_follow_up()
        with self.assertRaises(ValidationError):
            self.attempt(follow_up, staff=self.nurse_b)
        self.assertEqual(self.attempt(follow_up).attempt_number, 1)

    def test_other_center_staff_rejected(self) -> None:
        self.assert_field_error(
            "staff", self.attempt, self.make_follow_up(), staff=self.nurse_b
        )

    def test_bhw_only_for_assigned_patient(self) -> None:
        follow_up = self.make_follow_up()
        self.assert_field_error("staff", self.attempt, follow_up, staff=self.bhw_a)
        self.assign_patient_to_bhw()
        self.assertEqual(self.attempt(follow_up, staff=self.bhw_a).staff, self.bhw_a)

    def test_reached_blocks_more_attempts(self) -> None:
        follow_up = self.make_follow_up()
        self.attempt(follow_up, outcome=Outcome.REACHED)
        self.assert_field_error("follow_up", self.attempt, follow_up)
        self.assertEqual(follow_up.contact_attempts.count(), 1)

    def test_closed_rejected(self) -> None:
        follow_up = self.make_follow_up()
        close_follow_up(follow_up, closed_by=self.nurse_a, reason=Reason.OTHER)
        self.assert_field_error("follow_up", self.attempt, follow_up)


class CloseFollowUpTests(FollowUpServiceTestCase):
    def test_close_with_each_reason(self) -> None:
        for reason in Reason.values:
            with self.subTest(reason=reason):
                follow_up = self.make_follow_up()
                closed = close_follow_up(
                    follow_up, closed_by=self.nurse_a, reason=reason
                )
                closed.refresh_from_db()
                self.assertIsNotNone(closed.closed_at)
                self.assertEqual(closed.closed_by, self.nurse_a)
                self.assertEqual(closed.closure_reason, reason)

    def test_admin_can_close(self) -> None:
        closed = close_follow_up(
            self.make_follow_up(), closed_by=self.admin_a, reason=Reason.REACHED
        )
        self.assertEqual(closed.closed_by, self.admin_a)

    def test_invalid_closer_rejected_and_unchanged(self) -> None:
        follow_up = self.make_follow_up()
        for closer in (self.bhw_a, self.nurse_b):
            with self.subTest(closer=closer):
                self.assert_field_error(
                    "closed_by",
                    close_follow_up,
                    follow_up,
                    closed_by=closer,
                    reason=Reason.OTHER,
                )
        follow_up.refresh_from_db()
        self.assertIsNone(follow_up.closed_at)

    def test_invalid_reason_rejected(self) -> None:
        follow_up = self.make_follow_up()
        for reason in ("", "bogus"):
            with self.subTest(reason=reason):
                self.assert_field_error(
                    "closure_reason",
                    close_follow_up,
                    follow_up,
                    closed_by=self.nurse_a,
                    reason=reason,
                )

    def test_already_closed_rejected(self) -> None:
        follow_up = self.make_follow_up()
        close_follow_up(follow_up, closed_by=self.nurse_a, reason=Reason.OTHER)
        with self.assertRaises(ValidationError):
            close_follow_up(follow_up, closed_by=self.nurse_a, reason=Reason.OTHER)

    def test_does_not_change_appointment(self) -> None:
        follow_up = self.make_follow_up()
        close_follow_up(follow_up, closed_by=self.nurse_a, reason=Reason.OTHER)
        follow_up.appointment.refresh_from_db()
        self.assertEqual(follow_up.appointment.status, Status.SCHEDULED)


class EscalateFollowUpTests(FollowUpServiceTestCase):
    def test_needs_three_unsuccessful_attempts(self) -> None:
        follow_up = self.make_follow_up()
        self.add_attempts(follow_up, 2)
        with self.assertRaises(ValidationError):
            escalate_follow_up(follow_up, flagged_by=self.nurse_a, reason="x")
        self.attempt(follow_up)
        escalation = escalate_follow_up(
            follow_up, flagged_by=self.nurse_a, reason="  No answer.  "
        )
        self.assertEqual(escalation.reason, "No answer.")
        self.assertEqual(escalation.flagged_by, self.nurse_a)
        self.assertIsNone(escalation.resolved_at)

    def test_reached_blocks_escalation(self) -> None:
        follow_up = self.make_follow_up()
        self.add_attempts(follow_up, 2)
        self.attempt(follow_up, outcome=Outcome.REACHED)
        with self.assertRaises(ValidationError):
            escalate_follow_up(follow_up, flagged_by=self.nurse_a, reason="x")

    def test_invalid_flagger_rejected(self) -> None:
        follow_up = self.make_follow_up()
        self.add_attempts(follow_up)
        for flagger in (self.bhw_a, self.nurse_b):
            with self.subTest(flagger=flagger):
                self.assert_field_error(
                    "flagged_by",
                    escalate_follow_up,
                    follow_up,
                    flagged_by=flagger,
                    reason="x",
                )
        self.assertEqual(Escalation.objects.count(), 0)

    def test_blank_reason_rejected(self) -> None:
        follow_up = self.make_follow_up()
        self.add_attempts(follow_up)
        self.assert_field_error(
            "reason", escalate_follow_up, follow_up, flagged_by=self.nurse_a, reason="  "
        )

    def test_one_active_escalation_only(self) -> None:
        follow_up = self.make_follow_up()
        self.add_attempts(follow_up)
        escalate_follow_up(follow_up, flagged_by=self.nurse_a, reason="x")
        with self.assertRaises(ValidationError):
            escalate_follow_up(follow_up, flagged_by=self.admin_a, reason="y")
        self.assertEqual(Escalation.objects.count(), 1)

    def test_closed_rejected(self) -> None:
        follow_up = self.make_follow_up()
        self.add_attempts(follow_up)
        close_follow_up(follow_up, closed_by=self.nurse_a, reason=Reason.OTHER)
        self.assert_field_error(
            "follow_up",
            escalate_follow_up,
            follow_up,
            flagged_by=self.nurse_a,
            reason="x",
        )


class ResolveEscalationTests(FollowUpServiceTestCase):
    def escalated(self) -> tuple[FollowUp, Escalation]:
        follow_up = self.make_follow_up()
        self.add_attempts(follow_up)
        escalation = escalate_follow_up(
            follow_up, flagged_by=self.nurse_a, reason="No answer."
        )
        return follow_up, escalation

    def test_resolve(self) -> None:
        _, escalation = self.escalated()
        resolved = resolve_escalation(
            escalation, resolved_by=self.admin_a, resolution_notes="  Visited.  "
        )
        resolved.refresh_from_db()
        self.assertIsNotNone(resolved.resolved_at)
        self.assertEqual(resolved.resolved_by, self.admin_a)
        self.assertEqual(resolved.resolution_notes, "Visited.")

    def test_invalid_resolver_rejected_and_unchanged(self) -> None:
        _, escalation = self.escalated()
        for resolver in (self.bhw_a, self.nurse_b):
            with self.subTest(resolver=resolver):
                self.assert_field_error(
                    "resolved_by",
                    resolve_escalation,
                    escalation,
                    resolved_by=resolver,
                )
        escalation.refresh_from_db()
        self.assertIsNone(escalation.resolved_at)

    def test_already_resolved_rejected(self) -> None:
        _, escalation = self.escalated()
        resolve_escalation(escalation, resolved_by=self.admin_a)
        with self.assertRaises(ValidationError):
            resolve_escalation(escalation, resolved_by=self.admin_a)

    def test_can_escalate_again_after_resolve(self) -> None:
        follow_up, escalation = self.escalated()
        resolve_escalation(escalation, resolved_by=self.admin_a)
        escalate_follow_up(follow_up, flagged_by=self.nurse_a, reason="Again.")
        self.assertEqual(follow_up.escalations.count(), 2)

    def test_can_resolve_after_follow_up_closed(self) -> None:
        follow_up, escalation = self.escalated()
        close_follow_up(follow_up, closed_by=self.nurse_a, reason=Reason.REACHED)
        resolved = resolve_escalation(escalation, resolved_by=self.admin_a)
        self.assertIsNotNone(resolved.resolved_at)
