from datetime import timedelta

from django.urls import reverse
from django.utils import timezone
from rest_framework import status

from apps.appointments.models import Appointment
from apps.appointments.test_api import AppointmentApiTestCase
from apps.audit.models import AuditLog
from apps.follow_ups.models import ContactAttempt, Escalation, FollowUp

Outcome = ContactAttempt.Outcome
Action = AuditLog.Action


class FollowUpApiTestCase(AppointmentApiTestCase):
    @classmethod
    def setUpTestData(cls) -> None:
        super().setUpTestData()
        cls.follow_up_a = FollowUp.objects.create(
            appointment=cls.appointment_a,
            health_center=cls.center_a,
            assigned_to=cls.nurse_a,
        )
        cls.follow_up_unassigned = FollowUp.objects.create(
            appointment=cls.appointment_unassigned, health_center=cls.center_a
        )
        cls.follow_up_b = FollowUp.objects.create(
            appointment=cls.appointment_b, health_center=cls.center_b
        )

    @staticmethod
    def fu(name: str, *args: int) -> str:
        return reverse(f"follow_ups:{name}", args=args)

    def post(self, name: str, *args: int, data: dict | None = None):
        return self.client.post(self.fu(name, *args), data or {}, format="json")

    def ids(self, **params) -> set[int]:
        response = self.client.get(self.fu("list"), params)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        return {row["id"] for row in response.data["results"]}

    def add_attempts(
        self, follow_up: FollowUp, count: int = 3, outcome: str = Outcome.NO_ANSWER
    ) -> None:
        for _ in range(count):
            ContactAttempt.objects.create(
                follow_up=follow_up,
                channel=ContactAttempt.Channel.CALL,
                outcome=outcome,
                staff=self.nurse_a,
            )

    @staticmethod
    def attempt_payload(**overrides) -> dict:
        return {"channel": "call", "outcome": "no_answer"} | overrides


class FollowUpReadApiTests(FollowUpApiTestCase):
    def test_anonymous_denied(self) -> None:
        response = self.client.get(self.fu("list"))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_staff_list_own_center(self) -> None:
        both = {self.follow_up_a.pk, self.follow_up_unassigned.pk}
        for user in (self.admin_a, self.nurse_a):
            with self.subTest(user=user.username):
                self.login(user)
                self.assertEqual(self.ids(), both)

    def test_bhw_lists_assigned_patients_only(self) -> None:
        self.login(self.bhw_a)
        self.assertEqual(self.ids(), {self.follow_up_a.pk})

    def test_system_admin_lists_all(self) -> None:
        self.login(self.sysadmin)
        self.assertEqual(len(self.ids()), 3)

    def test_other_center_is_not_found(self) -> None:
        response = self.login(self.nurse_a).get(self.fu("detail", self.follow_up_b.pk))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_bhw_unassigned_is_not_found(self) -> None:
        response = self.login(self.bhw_a).get(
            self.fu("detail", self.follow_up_unassigned.pk)
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_detail_includes_history_and_audits(self) -> None:
        self.add_attempts(self.follow_up_a, 3)
        Escalation.objects.create(
            follow_up=self.follow_up_a, flagged_by=self.nurse_a, reason="No answer."
        )
        response = self.login(self.bhw_a).get(self.fu("detail", self.follow_up_a.pk))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["attempt_count"], 3)
        self.assertEqual(
            [row["attempt_number"] for row in response.data["contact_attempts"]],
            [1, 2, 3],
        )
        self.assertTrue(response.data["has_active_escalation"])
        self.assertEqual(response.data["patient"]["id"], self.patient_a.pk)
        self.assertEqual(response.data["assigned_to"]["id"], self.nurse_a.pk)
        self.assert_audit(Action.READ, self.follow_up_a, [])

    def test_filter_overdue(self) -> None:
        Appointment.objects.filter(pk=self.appointment_a.pk).update(
            scheduled_at=timezone.now() - timedelta(days=2)
        )
        self.login(self.nurse_a)
        self.assertEqual(self.ids(overdue="true"), {self.follow_up_a.pk})
        self.assertEqual(self.ids(overdue="false"), {self.follow_up_unassigned.pk})
        response = self.client.get(self.fu("detail", self.follow_up_a.pk))
        self.assertTrue(response.data["is_overdue"])

    def test_filter_is_open(self) -> None:
        FollowUp.objects.filter(pk=self.follow_up_unassigned.pk).update(
            closed_at=timezone.now(), closure_reason="other"
        )
        self.login(self.nurse_a)
        self.assertEqual(self.ids(is_open="true"), {self.follow_up_a.pk})
        self.assertEqual(self.ids(is_open="false"), {self.follow_up_unassigned.pk})

    def test_filter_escalated(self) -> None:
        self.add_attempts(self.follow_up_a, 3)
        Escalation.objects.create(
            follow_up=self.follow_up_a, flagged_by=self.nurse_a, reason="x"
        )
        self.login(self.admin_a)
        self.assertEqual(self.ids(escalated="true"), {self.follow_up_a.pk})
        self.assertEqual(self.ids(escalated="false"), {self.follow_up_unassigned.pk})

    def test_filter_assignee_and_patient(self) -> None:
        self.login(self.nurse_a)
        self.assertEqual(self.ids(assigned_to=self.nurse_a.pk), {self.follow_up_a.pk})
        self.assertEqual(
            self.ids(patient=self.patient_unassigned.pk),
            {self.follow_up_unassigned.pk},
        )

    def test_filter_cannot_widen_scope(self) -> None:
        self.login(self.nurse_a)
        self.assertEqual(self.ids(patient=self.patient_b.pk), set())

    def test_invalid_filters_rejected(self) -> None:
        self.login(self.nurse_a)
        for params in (
            {"overdue": "yes"},
            {"is_open": "1"},
            {"escalated": "maybe"},
            {"assigned_to": "x"},
            {"patient": "0"},
        ):
            with self.subTest(params=params):
                response = self.client.get(self.fu("list"), params)
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


class FollowUpCreateAssignApiTests(FollowUpApiTestCase):
    def test_create(self) -> None:
        appointment = self.book(self.patient_a, self.type_a)
        response = self.login(self.nurse_a).post(
            self.fu("list"),
            {"appointment": appointment.pk, "assigned_to": self.nurse_a.pk},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        follow_up = FollowUp.objects.get(pk=response.data["id"])
        self.assertEqual(follow_up.created_by, self.nurse_a)
        self.assertEqual(follow_up.assigned_to, self.nurse_a)
        self.assertEqual(response.data["is_open"], True)
        self.assert_audit(Action.CREATE, follow_up, ["appointment", "assigned_to"])

    def test_create_rejects_invalid_input(self) -> None:
        fresh = self.book(self.patient_a, self.type_a)
        completed = self.book(self.patient_a, self.type_a)
        Appointment.objects.filter(pk=completed.pk).update(
            status=Appointment.Status.COMPLETED
        )
        cases = [
            ("appointment", {"appointment": self.appointment_b.pk}),
            ("appointment", {"appointment": self.appointment_a.pk}),
            ("appointment", {"appointment": completed.pk}),
            ("assigned_to", {"appointment": fresh.pk, "assigned_to": self.bhw_a.pk}),
            ("assigned_to", {"appointment": fresh.pk, "assigned_to": self.nurse_b.pk}),
        ]
        self.login(self.nurse_a)
        for field, data in cases:
            with self.subTest(field=field, data=data):
                response = self.client.post(self.fu("list"), data, format="json")
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertIn(field, response.data)
        self.assertEqual(FollowUp.objects.count(), 3)

    def test_bhw_cannot_manage(self) -> None:
        self.login(self.bhw_a)
        pk = self.follow_up_a.pk
        responses = [
            self.client.post(self.fu("list"), {}, format="json"),
            self.post("assign", pk),
            self.post("close", pk),
            self.post("escalate", pk),
            self.post("resolve-escalation", pk),
        ]
        for response in responses:
            self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_assign_and_clear(self) -> None:
        pk = self.follow_up_unassigned.pk
        self.login(self.admin_a)
        response = self.post("assign", pk, data={"assigned_to": self.nurse_a.pk})
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data["assigned_to"]["id"], self.nurse_a.pk)
        response = self.post("assign", pk, data={"assigned_to": None})
        self.assertIsNone(response.data["assigned_to"])
        self.assertEqual(
            AuditLog.objects.filter(
                action=Action.UPDATE,
                target_type=FollowUp._meta.label,
                target_id=str(pk),
                changed_fields=["assigned_to"],
            ).count(),
            2,
        )

    def test_assign_same_assignee_is_not_audited(self) -> None:
        response = self.login(self.nurse_a).post(
            self.fu("assign", self.follow_up_a.pk),
            {"assigned_to": self.nurse_a.pk},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(AuditLog.objects.exists())

    def test_assign_rejects_invalid_input(self) -> None:
        pk = self.follow_up_unassigned.pk
        self.login(self.nurse_a)
        for data in (
            {},
            {"assigned_to": self.bhw_a.pk},
            {"assigned_to": self.admin_a.pk},
            {"assigned_to": self.nurse_b.pk},
        ):
            with self.subTest(data=data):
                response = self.post("assign", pk, data=data)
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertIn("assigned_to", response.data)


class ContactAttemptApiTests(FollowUpApiTestCase):
    def test_staff_log_attempt(self) -> None:
        response = self.login(self.nurse_a).post(
            self.fu("attempts", self.follow_up_a.pk),
            self.attempt_payload(notes="  Phone off.  "),
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(response.data["attempt_count"], 1)
        row = response.data["contact_attempts"][0]
        self.assertEqual(row["attempt_number"], 1)
        self.assertEqual(row["staff"]["id"], self.nurse_a.pk)
        self.assertEqual(row["notes"], "Phone off.")
        self.assertFalse(row["is_successful"])
        self.assert_audit(Action.UPDATE, self.follow_up_a, ["contact_attempts"])

    def test_bhw_logs_for_assigned_patient(self) -> None:
        response = self.login(self.bhw_a).post(
            self.fu("attempts", self.follow_up_a.pk),
            self.attempt_payload(outcome="reached"),
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        row = response.data["contact_attempts"][0]
        self.assertEqual(row["staff"]["id"], self.bhw_a.pk)
        self.assertTrue(row["is_successful"])

    def test_bhw_unassigned_patient_is_not_found(self) -> None:
        response = self.login(self.bhw_a).post(
            self.fu("attempts", self.follow_up_unassigned.pk),
            self.attempt_payload(),
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_system_admin_cannot_log(self) -> None:
        response = self.login(self.sysadmin).post(
            self.fu("attempts", self.follow_up_a.pk),
            self.attempt_payload(),
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_invalid_input_rejected(self) -> None:
        self.login(self.nurse_a)
        cases = {
            "channel": {"channel": "pigeon"},
            "outcome": {"outcome": "bogus"},
            "attempted_at": {
                "attempted_at": (timezone.now() + timedelta(hours=1)).isoformat()
            },
        }
        for field, overrides in cases.items():
            with self.subTest(field=field):
                response = self.post(
                    "attempts",
                    self.follow_up_a.pk,
                    data=self.attempt_payload(**overrides),
                )
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertIn(field, response.data)
        self.assertFalse(self.follow_up_a.contact_attempts.exists())

    def test_fourth_attempt_rejected(self) -> None:
        self.add_attempts(self.follow_up_a, 3)
        response = self.login(self.nurse_a).post(
            self.fu("attempts", self.follow_up_a.pk),
            self.attempt_payload(),
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(self.follow_up_a.contact_attempts.count(), 3)

    def test_reached_blocks_more_attempts(self) -> None:
        self.add_attempts(self.follow_up_a, 1, Outcome.REACHED)
        response = self.login(self.nurse_a).post(
            self.fu("attempts", self.follow_up_a.pk),
            self.attempt_payload(),
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("follow_up", response.data)


class CloseEscalateApiTests(FollowUpApiTestCase):
    def test_close(self) -> None:
        response = self.login(self.nurse_a).post(
            self.fu("close", self.follow_up_a.pk),
            {"reason": "rescheduled"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertFalse(response.data["is_open"])
        self.assertEqual(response.data["closure_reason"], "rescheduled")
        self.assertEqual(response.data["closed_by"]["id"], self.nurse_a.pk)
        self.assert_audit(
            Action.UPDATE,
            self.follow_up_a,
            ["closed_at", "closed_by", "closure_reason"],
        )

    def test_close_rejects_invalid_input(self) -> None:
        self.login(self.nurse_a)
        for data in ({}, {"reason": "bogus"}):
            with self.subTest(data=data):
                response = self.post("close", self.follow_up_a.pk, data=data)
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertIn("reason", response.data)

    def test_close_twice_rejected(self) -> None:
        self.login(self.nurse_a)
        self.post("close", self.follow_up_a.pk, data={"reason": "other"})
        response = self.post("close", self.follow_up_a.pk, data={"reason": "other"})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_closed_rejects_new_attempts(self) -> None:
        self.login(self.nurse_a)
        self.post("close", self.follow_up_a.pk, data={"reason": "other"})
        response = self.post(
            "attempts", self.follow_up_a.pk, data=self.attempt_payload()
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_close_does_not_change_appointment(self) -> None:
        self.login(self.nurse_a)
        self.post("close", self.follow_up_a.pk, data={"reason": "other"})
        self.appointment_a.refresh_from_db()
        self.assertEqual(self.appointment_a.status, Appointment.Status.SCHEDULED)

    def test_escalate_after_three_unsuccessful(self) -> None:
        self.add_attempts(self.follow_up_a, 3)
        response = self.login(self.nurse_a).post(
            self.fu("escalate", self.follow_up_a.pk),
            {"reason": "  No answer.  "},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertTrue(response.data["has_active_escalation"])
        escalation = response.data["escalations"][0]
        self.assertEqual(escalation["reason"], "No answer.")
        self.assertEqual(escalation["flagged_by"]["id"], self.nurse_a.pk)
        self.assert_audit(Action.UPDATE, self.follow_up_a, ["escalation_flagged"])

    def test_escalate_too_early_rejected(self) -> None:
        self.add_attempts(self.follow_up_a, 2)
        response = self.login(self.nurse_a).post(
            self.fu("escalate", self.follow_up_a.pk), {"reason": "x"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(Escalation.objects.exists())

    def test_escalate_blocked_after_reached(self) -> None:
        self.add_attempts(self.follow_up_a, 2)
        self.add_attempts(self.follow_up_a, 1, Outcome.REACHED)
        response = self.login(self.nurse_a).post(
            self.fu("escalate", self.follow_up_a.pk), {"reason": "x"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_escalate_requires_reason(self) -> None:
        self.add_attempts(self.follow_up_a, 3)
        self.login(self.nurse_a)
        for data in ({}, {"reason": "   "}):
            with self.subTest(data=data):
                response = self.post("escalate", self.follow_up_a.pk, data=data)
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertIn("reason", response.data)

    def test_second_active_escalation_rejected(self) -> None:
        self.add_attempts(self.follow_up_a, 3)
        self.login(self.nurse_a)
        self.post("escalate", self.follow_up_a.pk, data={"reason": "x"})
        response = self.post("escalate", self.follow_up_a.pk, data={"reason": "y"})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Escalation.objects.count(), 1)


class ResolveEscalationApiTests(FollowUpApiTestCase):
    def setUp(self) -> None:
        self.add_attempts(self.follow_up_a, 3)
        Escalation.objects.create(
            follow_up=self.follow_up_a, flagged_by=self.nurse_a, reason="No answer."
        )

    def test_admin_resolves(self) -> None:
        response = self.login(self.admin_a).post(
            self.fu("resolve-escalation", self.follow_up_a.pk),
            {"resolution_notes": "  Visited home.  "},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertFalse(response.data["has_active_escalation"])
        escalation = response.data["escalations"][0]
        self.assertEqual(escalation["resolved_by"]["id"], self.admin_a.pk)
        self.assertEqual(escalation["resolution_notes"], "Visited home.")
        self.assert_audit(Action.UPDATE, self.follow_up_a, ["escalation_resolved"])

    def test_nurse_cannot_resolve(self) -> None:
        response = self.login(self.nurse_a).post(
            self.fu("resolve-escalation", self.follow_up_a.pk), {}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_no_active_escalation_rejected(self) -> None:
        self.login(self.admin_a)
        self.post("resolve-escalation", self.follow_up_a.pk)
        response = self.post("resolve-escalation", self.follow_up_a.pk)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("escalation", response.data)

    def test_other_center_is_not_found(self) -> None:
        response = self.login(self.admin_a).post(
            self.fu("resolve-escalation", self.follow_up_b.pk), {}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
