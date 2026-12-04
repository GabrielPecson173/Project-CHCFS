from apps.appointments.models import Appointment
from apps.appointments.services import change_status
from apps.follow_ups.models import FollowUp
from apps.follow_ups.test_services import FollowUpServiceTestCase

Status = Appointment.Status


class AutoFollowUpTests(FollowUpServiceTestCase):
    def mark(self, appointment: Appointment, status: str = Status.MISSED):
        return change_status(appointment, status=status, changed_by=self.admin_a)

    def test_missed_creates_follow_up(self) -> None:
        appointment = self.make_appointment(assigned_staff=self.nurse_a)
        follow_up = self.mark(appointment).created_follow_up
        self.assertEqual(follow_up.appointment, appointment)
        self.assertEqual(follow_up.assigned_to, self.nurse_a)
        self.assertEqual(follow_up.created_by, self.admin_a)

    def test_non_nurse_staff_left_unassigned(self) -> None:
        appointment = self.make_appointment(assigned_staff=self.admin_a)
        self.assertIsNone(self.mark(appointment).created_follow_up.assigned_to)

    def test_existing_follow_up_not_duplicated(self) -> None:
        follow_up = self.make_follow_up()
        self.assertIsNone(self.mark(follow_up.appointment).created_follow_up)
        self.assertEqual(FollowUp.objects.count(), 1)

    def test_other_status_creates_nothing(self) -> None:
        self.mark(self.make_appointment(), Status.COMPLETED)
        self.assertFalse(FollowUp.objects.exists())
