from datetime import date, datetime

from django.contrib.auth.models import AnonymousUser
from django.test import TestCase
from django.utils import timezone

from apps.accounts.models import User
from apps.appointments.models import Appointment, AppointmentType
from apps.appointments.selectors import appointment_list, appointment_type_list
from apps.health_centers.models import HealthCenter
from apps.patients.models import Patient
from apps.patients.services import create_patient


def aware(year: int, month: int, day: int, hour: int = 9) -> datetime:
    return timezone.make_aware(datetime(year, month, day, hour))


class AppointmentSelectorTestCase(TestCase):
    @classmethod
    def setUpTestData(cls) -> None:
        cls.center_a = HealthCenter.objects.create(
            name="Center A",
            barangay="Barangay A",
            municipality="City A",
            province="Province A",
        )
        cls.center_b = HealthCenter.objects.create(
            name="Center B",
            barangay="Barangay B",
            municipality="City B",
            province="Province B",
        )
        cls.sysadmin = cls.create_user("sysadmin", User.Role.SYSTEM_ADMIN, None)
        cls.nurse_a = cls.create_user(
            "nurse.a", User.Role.NURSE_MIDWIFE, cls.center_a
        )
        cls.admin_a = cls.create_user(
            "admin.a", User.Role.HEALTH_CENTER_ADMIN, cls.center_a
        )
        cls.bhw_b = cls.create_user("bhw.b", User.Role.BHW, cls.center_b)

        cls.patient_a1 = cls.create_patient(cls.center_a, "Maria", "Santos")
        cls.patient_a2 = cls.create_patient(cls.center_a, "Juan", "Cruz")
        cls.patient_b1 = cls.create_patient(cls.center_b, "Ana", "Reyes")
        cls.patient_b2 = cls.create_patient(cls.center_b, "Pedro", "Lopez")
        # BHW only sees appointments of patients assigned to them.
        Patient.objects.filter(pk=cls.patient_b1.pk).update(assigned_bhw=cls.bhw_b)
        cls.patient_b1.refresh_from_db()

        cls.type_a = AppointmentType.objects.create(
            health_center=cls.center_a, name="Prenatal"
        )
        cls.type_a_other = AppointmentType.objects.create(
            health_center=cls.center_a, name="Immunization"
        )
        cls.type_a_inactive = AppointmentType.objects.create(
            health_center=cls.center_a, name="Retired", is_active=False
        )
        cls.type_b = AppointmentType.objects.create(
            health_center=cls.center_b, name="Prenatal"
        )

        cls.appt_a1 = cls.create_appointment(
            cls.patient_a1,
            cls.type_a,
            aware(2030, 1, 10),
            assigned_staff=cls.nurse_a,
        )
        cls.appt_a2 = cls.create_appointment(
            cls.patient_a2,
            cls.type_a_other,
            aware(2030, 1, 11),
            status=Appointment.Status.CONFIRMED,
            assigned_staff=cls.admin_a,
        )
        cls.appt_a3 = cls.create_appointment(
            cls.patient_a1,
            cls.type_a,
            aware(2030, 1, 12),
            status=Appointment.Status.COMPLETED,
        )
        cls.appt_b1 = cls.create_appointment(
            cls.patient_b1, cls.type_b, aware(2030, 1, 10)
        )
        cls.appt_b2 = cls.create_appointment(
            cls.patient_b2, cls.type_b, aware(2030, 1, 10)
        )

    @classmethod
    def create_user(
        cls, username: str, role: str, health_center: HealthCenter | None
    ) -> User:
        return User.objects.create_user(
            username=username,
            email=f"{username}@example.com",
            password="Test-Passw0rd!42",
            role=role,
            health_center=health_center,
        )

    @classmethod
    def create_patient(
        cls, center: HealthCenter, first_name: str, last_name: str
    ) -> Patient:
        return create_patient(
            health_center=center,
            first_name=first_name,
            last_name=last_name,
            date_of_birth=date(1990, 1, 1),
            email="patient@example.com",
        )

    @classmethod
    def create_appointment(
        cls,
        patient: Patient,
        appointment_type: AppointmentType,
        scheduled_at: datetime,
        **extra,
    ) -> Appointment:
        return Appointment.objects.create(
            patient=patient,
            health_center=patient.health_center,
            appointment_type=appointment_type,
            scheduled_at=scheduled_at,
            **extra,
        )


class AppointmentScopeTests(AppointmentSelectorTestCase):
    def test_center_user_sees_own_center_only(self) -> None:
        self.assertEqual(
            set(appointment_list(self.nurse_a)),
            {self.appt_a1, self.appt_a2, self.appt_a3},
        )

    def test_bhw_sees_assigned_patients_only(self) -> None:
        self.assertEqual(set(appointment_list(self.bhw_b)), {self.appt_b1})

    def test_system_admin_sees_all(self) -> None:
        self.assertEqual(
            set(appointment_list(self.sysadmin)),
            {
                self.appt_a1,
                self.appt_a2,
                self.appt_a3,
                self.appt_b1,
                self.appt_b2,
            },
        )

    def test_anonymous_sees_nothing(self) -> None:
        self.assertFalse(appointment_list(AnonymousUser()).exists())

    def test_inactive_patient_appointments_still_listed(self) -> None:
        self.patient_a1.is_active = False
        self.patient_a1.save(update_fields=["is_active"])
        self.assertIn(self.appt_a1, appointment_list(self.nurse_a))

    def test_ordered_by_scheduled_at(self) -> None:
        self.assertEqual(
            list(appointment_list(self.nurse_a)),
            [self.appt_a1, self.appt_a2, self.appt_a3],
        )


class AppointmentFilterTests(AppointmentSelectorTestCase):
    def test_filter_by_status(self) -> None:
        result = appointment_list(
            self.nurse_a, status=Appointment.Status.CONFIRMED
        )
        self.assertEqual(set(result), {self.appt_a2})

    def test_filter_by_patient(self) -> None:
        result = appointment_list(self.nurse_a, patient_id=self.patient_a1.pk)
        self.assertEqual(set(result), {self.appt_a1, self.appt_a3})

    def test_filter_by_appointment_type(self) -> None:
        result = appointment_list(
            self.nurse_a, appointment_type_id=self.type_a_other.pk
        )
        self.assertEqual(set(result), {self.appt_a2})

    def test_filter_by_assigned_staff(self) -> None:
        result = appointment_list(self.nurse_a, assigned_staff_id=self.admin_a.pk)
        self.assertEqual(set(result), {self.appt_a2})

    def test_date_range_is_inclusive(self) -> None:
        result = appointment_list(
            self.nurse_a,
            date_from=date(2030, 1, 10),
            date_to=date(2030, 1, 11),
        )
        self.assertEqual(set(result), {self.appt_a1, self.appt_a2})

    def test_date_from_only(self) -> None:
        result = appointment_list(self.nurse_a, date_from=date(2030, 1, 12))
        self.assertEqual(set(result), {self.appt_a3})

    def test_date_to_only(self) -> None:
        result = appointment_list(self.nurse_a, date_to=date(2030, 1, 10))
        self.assertEqual(set(result), {self.appt_a1})

    def test_filter_cannot_widen_scope(self) -> None:
        result = appointment_list(self.nurse_a, patient_id=self.patient_b1.pk)
        self.assertFalse(result.exists())

    def test_bhw_filter_cannot_widen_scope(self) -> None:
        result = appointment_list(self.bhw_b, patient_id=self.patient_b2.pk)
        self.assertFalse(result.exists())


class AppointmentSearchTests(AppointmentSelectorTestCase):
    def test_search_by_first_name(self) -> None:
        self.assertEqual(
            set(appointment_list(self.nurse_a, search="maria")),
            {self.appt_a1, self.appt_a3},
        )

    def test_search_by_name_words_across_fields(self) -> None:
        self.assertEqual(
            set(appointment_list(self.nurse_a, search="juan cruz")),
            {self.appt_a2},
        )

    def test_search_by_patient_number(self) -> None:
        result = appointment_list(self.nurse_a, search=str(self.patient_a2.number))
        self.assertIn(self.appt_a2, result)

    def test_search_overlong_digits_does_not_error(self) -> None:
        result = appointment_list(self.nurse_a, search="9" * 30)
        self.assertFalse(result.exists())

    def test_search_no_match(self) -> None:
        self.assertFalse(appointment_list(self.nurse_a, search="zzz").exists())

    def test_blank_search_ignored(self) -> None:
        self.assertEqual(len(appointment_list(self.nurse_a, search="   ")), 3)


class AppointmentTypeListTests(AppointmentSelectorTestCase):
    def test_center_user_sees_own_center_active_types(self) -> None:
        self.assertEqual(
            set(appointment_type_list(self.nurse_a)),
            {self.type_a, self.type_a_other},
        )

    def test_include_inactive(self) -> None:
        self.assertEqual(
            set(appointment_type_list(self.nurse_a, include_inactive=True)),
            {self.type_a, self.type_a_other, self.type_a_inactive},
        )

    def test_system_admin_sees_all_active(self) -> None:
        self.assertEqual(
            set(appointment_type_list(self.sysadmin)),
            {self.type_a, self.type_a_other, self.type_b},
        )

    def test_bhw_sees_own_center_types(self) -> None:
        self.assertEqual(set(appointment_type_list(self.bhw_b)), {self.type_b})

    def test_anonymous_sees_nothing(self) -> None:
        self.assertFalse(appointment_type_list(AnonymousUser()).exists())
