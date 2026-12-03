from datetime import timedelta

from django.contrib.auth.models import AnonymousUser
from django.utils import timezone

from apps.appointments.models import Appointment
from apps.appointments.test_selectors import AppointmentSelectorTestCase, aware
from apps.follow_ups.models import ContactAttempt, Escalation, FollowUp
from apps.follow_ups.selectors import follow_up_list

# After a1 (Jan 10) and a2 (Jan 11 09:00). Before a3 (Jan 12).
NOW = aware(2030, 1, 11, 12)


class FollowUpSelectorTestCase(AppointmentSelectorTestCase):
    @classmethod
    def setUpTestData(cls) -> None:
        super().setUpTestData()
        Status = Appointment.Status
        cls.appt_a4 = cls.create_appointment(
            cls.patient_a2, cls.type_a, aware(2030, 1, 9), status=Status.MISSED
        )
        cls.appt_a5 = cls.create_appointment(
            cls.patient_a2, cls.type_a, aware(2030, 1, 8), status=Status.CANCELLED
        )
        cls.appt_a6 = cls.create_appointment(
            cls.patient_a2, cls.type_a, aware(2030, 1, 20)
        )
        cls.appt_a7 = cls.create_appointment(
            cls.patient_a2, cls.type_a, aware(2030, 1, 7)
        )

        cls.fu_a1 = cls.create_follow_up(cls.appt_a1, assigned_to=cls.nurse_a)
        cls.fu_a2 = cls.create_follow_up(cls.appt_a2)
        cls.fu_a3 = cls.create_follow_up(cls.appt_a3)
        cls.fu_a4 = cls.create_follow_up(cls.appt_a4)
        cls.fu_a5 = cls.create_follow_up(cls.appt_a5)
        cls.fu_a6 = cls.create_follow_up(cls.appt_a6)
        cls.fu_a7 = cls.create_follow_up(
            cls.appt_a7,
            closed_at=aware(2030, 1, 8),
            closure_reason=FollowUp.ClosureReason.OTHER,
        )
        cls.fu_b1 = cls.create_follow_up(cls.appt_b1)
        cls.fu_b2 = cls.create_follow_up(cls.appt_b2)

        # a1: active escalation. a2: resolved escalation.
        for follow_up in (cls.fu_a1, cls.fu_a2):
            for _ in range(3):
                ContactAttempt.objects.create(
                    follow_up=follow_up,
                    channel=ContactAttempt.Channel.CALL,
                    outcome=ContactAttempt.Outcome.NO_ANSWER,
                    staff=cls.nurse_a,
                )
        Escalation.objects.create(
            follow_up=cls.fu_a1, flagged_by=cls.nurse_a, reason="No answer"
        )
        Escalation.objects.create(
            follow_up=cls.fu_a2,
            flagged_by=cls.nurse_a,
            reason="No answer",
            flagged_at=timezone.now() - timedelta(hours=1),
            resolved_at=timezone.now(),
            resolved_by=cls.admin_a,
        )

    @classmethod
    def create_follow_up(cls, appointment: Appointment, **extra) -> FollowUp:
        return FollowUp.objects.create(
            appointment=appointment,
            health_center=appointment.health_center,
            **extra,
        )


class FollowUpScopeTests(FollowUpSelectorTestCase):
    def test_center_user_sees_own_center_only(self) -> None:
        self.assertEqual(
            set(follow_up_list(self.nurse_a)),
            {
                self.fu_a1,
                self.fu_a2,
                self.fu_a3,
                self.fu_a4,
                self.fu_a5,
                self.fu_a6,
                self.fu_a7,
            },
        )

    def test_bhw_sees_assigned_patients_only(self) -> None:
        self.assertEqual(set(follow_up_list(self.bhw_b)), {self.fu_b1})

    def test_system_admin_sees_all(self) -> None:
        self.assertEqual(len(follow_up_list(self.sysadmin)), 9)

    def test_anonymous_sees_nothing(self) -> None:
        self.assertFalse(follow_up_list(AnonymousUser()).exists())

    def test_filter_cannot_widen_scope(self) -> None:
        result = follow_up_list(self.nurse_a, patient_id=self.patient_b1.pk)
        self.assertFalse(result.exists())

    def test_bhw_filter_cannot_widen_scope(self) -> None:
        result = follow_up_list(self.bhw_b, patient_id=self.patient_b2.pk)
        self.assertFalse(result.exists())


class FollowUpOverdueTests(FollowUpSelectorTestCase):
    def test_overdue_statuses_and_time(self) -> None:
        # a1 scheduled, a2 confirmed, a4 missed. Not a3 completed, a5 cancelled,
        # a6 future, a7 closed.
        result = follow_up_list(self.nurse_a, overdue=True, now=NOW)
        self.assertEqual(set(result), {self.fu_a1, self.fu_a2, self.fu_a4})

    def test_not_overdue(self) -> None:
        result = follow_up_list(self.nurse_a, overdue=False, now=NOW)
        self.assertEqual(
            set(result), {self.fu_a3, self.fu_a5, self.fu_a6, self.fu_a7}
        )

    def test_overdue_ordered_oldest_first(self) -> None:
        result = follow_up_list(self.nurse_a, overdue=True, now=NOW)
        self.assertEqual(list(result), [self.fu_a4, self.fu_a1, self.fu_a2])

    def test_overdue_follows_the_clock(self) -> None:
        early = aware(2030, 1, 1)
        self.assertFalse(follow_up_list(self.nurse_a, overdue=True, now=early).exists())

    def test_default_now_is_real_now(self) -> None:
        # All fixture appointments are in 2030.
        self.assertFalse(follow_up_list(self.nurse_a, overdue=True).exists())

    def test_overdue_flag_annotated(self) -> None:
        flags = {
            follow_up.pk: follow_up.is_overdue
            for follow_up in follow_up_list(self.nurse_a, now=NOW)
        }
        self.assertTrue(flags[self.fu_a1.pk])
        self.assertFalse(flags[self.fu_a3.pk])

    def test_bhw_overdue_scoped(self) -> None:
        result = follow_up_list(self.bhw_b, overdue=True, now=NOW)
        self.assertEqual(set(result), {self.fu_b1})


class FollowUpFilterTests(FollowUpSelectorTestCase):
    def test_open_only(self) -> None:
        result = follow_up_list(self.nurse_a, is_open=True)
        self.assertNotIn(self.fu_a7, result)
        self.assertEqual(len(result), 6)

    def test_closed_only(self) -> None:
        self.assertEqual(
            set(follow_up_list(self.nurse_a, is_open=False)), {self.fu_a7}
        )

    def test_escalated_only_counts_active(self) -> None:
        self.assertEqual(
            set(follow_up_list(self.nurse_a, escalated=True)), {self.fu_a1}
        )

    def test_not_escalated(self) -> None:
        result = follow_up_list(self.nurse_a, escalated=False)
        self.assertNotIn(self.fu_a1, result)
        self.assertIn(self.fu_a2, result)

    def test_filter_by_assignee(self) -> None:
        result = follow_up_list(self.nurse_a, assigned_to_id=self.nurse_a.pk)
        self.assertEqual(set(result), {self.fu_a1})

    def test_filter_by_patient(self) -> None:
        result = follow_up_list(self.nurse_a, patient_id=self.patient_a1.pk)
        self.assertEqual(set(result), {self.fu_a1, self.fu_a3})
