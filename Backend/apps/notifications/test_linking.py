from datetime import date

from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase

from apps.accounts.models import User
from apps.health_centers.models import HealthCenter
from apps.notifications.linking import (
    link_patient,
    route_conversation,
    unlink_patient,
)
from apps.notifications.models import (
    Conversation,
    InboundEvent,
    InboundMessage,
    SmsLine,
)
from apps.patients.models import Patient, PatientPreference


class ConversationLinkingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.center = HealthCenter.objects.create(
            name="Link A", barangay="B", municipality="M", province="P"
        )
        cls.other_center = HealthCenter.objects.create(
            name="Link B", barangay="B", municipality="M", province="P"
        )
        cls.sysadmin = cls.make_user("lnk_sys", User.Role.SYSTEM_ADMIN, None)
        cls.admin = cls.make_user("lnk_admin", User.Role.HEALTH_CENTER_ADMIN)
        cls.nurse = cls.make_user("lnk_nurse", User.Role.NURSE_MIDWIFE)
        cls.nurse_two = cls.make_user("lnk_nurse_two", User.Role.NURSE_MIDWIFE)
        cls.bhw = cls.make_user("lnk_bhw", User.Role.BHW)
        cls.other_bhw = cls.make_user("lnk_other_bhw", User.Role.BHW)
        cls.patient = cls.make_patient(1, cls.bhw)
        cls.free_patient = cls.make_patient(2, None)
        cls.other_bhw_patient = cls.make_patient(3, cls.other_bhw)
        cls.foreign_patient = cls.make_patient(1, None, cls.other_center)
        cls.line = SmsLine.objects.create(key="link-line")
        cls.counter = 0

    @classmethod
    def make_user(cls, username, role, center=...):
        return User.objects.create_user(
            username=username,
            email=f"{username}@example.com",
            password="x",
            role=role,
            health_center=cls.center if center is ... else center,
        )

    @classmethod
    def make_patient(cls, number, bhw, center=None):
        return Patient.objects.create(
            health_center=center or cls.center,
            number=number,
            first_name="Test",
            last_name=f"Patient{number}",
            date_of_birth=date(1990, 1, 1),
            contact_number="09171234567",
            assigned_bhw=bhw,
        )

    def make_conversation(self, *, owner=None, patient=None, center=..., line=None):
        type(self).counter += 1
        return Conversation.objects.create(
            line=line or self.line,
            contact_phone=f"+63917000{self.counter:04d}",
            health_center=self.center if center is ... else center,
            patient=patient,
            assigned_to=owner,
        )

    def add_message(self, conversation, *, body="Hello", opt_out=False):
        type(self).counter += 1
        event = InboundEvent.objects.create(
            provider="smsgate",
            event_id=f"evt-{self.counter}",
            event_type="sms:received",
        )
        return InboundMessage.objects.create(
            event=event,
            conversation=conversation,
            health_center=conversation.health_center,
            patient=conversation.patient,
            phone=conversation.contact_phone,
            body=body,
            is_opt_out=opt_out,
        )

    # Routing

    def test_sysadmin_routes_unrouted_and_messages_follow(self):
        row = self.make_conversation(center=None)
        message = self.add_message(row)
        conversation, changed = route_conversation(
            row, health_center=self.center, actor=self.sysadmin
        )
        self.assertTrue(changed)
        self.assertEqual(conversation.health_center, self.center)
        message.refresh_from_db()
        self.assertEqual(message.health_center, self.center)

    def test_route_rejects_bad_targets(self):
        row = self.make_conversation(center=None)
        locked_line = SmsLine.objects.create(
            key="link-locked", health_center=self.other_center
        )
        locked_row = self.make_conversation(center=None, line=locked_line)
        self.other_center.is_active = False
        self.other_center.save(update_fields=["is_active"])
        cases = ((row, self.other_center), (locked_row, self.center))
        for target, center in cases:
            with self.subTest(center=center.name):
                with self.assertRaises(ValidationError):
                    route_conversation(target, health_center=center, actor=self.sysadmin)
        row.refresh_from_db()
        self.assertIsNone(row.health_center)

    def test_only_sysadmin_routes_unrouted(self):
        row = self.make_conversation(center=None)
        for actor in (self.admin, self.nurse, self.bhw):
            with self.subTest(actor=actor.username):
                with self.assertRaises(PermissionDenied):
                    route_conversation(row, health_center=self.center, actor=actor)

    def test_routed_conversation_is_out_of_reach(self):
        row = self.make_conversation()
        with self.assertRaises(PermissionDenied):
            route_conversation(row, health_center=self.center, actor=self.sysadmin)

    # Linking

    def test_admin_links_patient_and_messages_follow(self):
        row = self.make_conversation()
        message = self.add_message(row)
        conversation, changed = link_patient(
            row, patient=self.patient, actor=self.admin
        )
        self.assertTrue(changed)
        self.assertEqual(conversation.patient, self.patient)
        message.refresh_from_db()
        self.assertEqual(message.patient, self.patient)

    def test_nurse_owner_links(self):
        row = self.make_conversation(owner=self.nurse)
        _, changed = link_patient(row, patient=self.free_patient, actor=self.nurse)
        self.assertTrue(changed)

    def test_link_same_patient_is_no_change(self):
        row = self.make_conversation(patient=self.patient)
        _, changed = link_patient(row, patient=self.patient, actor=self.admin)
        self.assertFalse(changed)

    def test_link_cannot_replace_patient(self):
        row = self.make_conversation(patient=self.patient)
        with self.assertRaises(ValidationError):
            link_patient(row, patient=self.free_patient, actor=self.admin)
        row.refresh_from_db()
        self.assertEqual(row.patient, self.patient)

    def test_bad_patients_rejected(self):
        inactive = self.make_patient(4, None)
        inactive.is_active = False
        inactive.save(update_fields=["is_active"])
        row = self.make_conversation()
        for patient in (self.foreign_patient, inactive):
            with self.subTest(patient=str(patient)):
                with self.assertRaises(ValidationError):
                    link_patient(row, patient=patient, actor=self.admin)
        row.refresh_from_db()
        self.assertIsNone(row.patient)

    def test_bhw_cannot_link(self):
        row = self.make_conversation(owner=self.bhw, patient=self.patient)
        unlinked = self.make_conversation(owner=self.bhw)
        for target in (row, unlinked):
            with self.subTest(conversation=target.pk):
                with self.assertRaises(PermissionDenied):
                    link_patient(target, patient=self.patient, actor=self.bhw)

    def test_link_cannot_strand_bhw_owner(self):
        row = self.make_conversation(owner=self.bhw, patient=None)
        with self.assertRaises(ValidationError):
            link_patient(row, patient=self.other_bhw_patient, actor=self.admin)
        row.refresh_from_db()
        self.assertIsNone(row.patient)

    def test_invisible_conversation_cannot_be_linked(self):
        row = self.make_conversation(owner=self.nurse)
        for actor in (self.nurse_two, self.sysadmin):
            with self.subTest(actor=actor.username):
                with self.assertRaises(PermissionDenied):
                    link_patient(row, patient=self.patient, actor=actor)

    def test_link_honors_earlier_opt_out(self):
        row = self.make_conversation()
        self.add_message(row, body="STOP", opt_out=True)
        link_patient(row, patient=self.patient, actor=self.admin)
        preference = PatientPreference.objects.get(patient=self.patient)
        self.assertEqual(preference.consent_status, PatientPreference.Consent.DECLINED)

    def test_link_without_opt_out_leaves_consent(self):
        row = self.make_conversation()
        self.add_message(row)
        link_patient(row, patient=self.patient, actor=self.admin)
        self.assertFalse(PatientPreference.objects.filter(patient=self.patient).exists())

    # Unlinking

    def test_admin_unlinks_and_messages_follow(self):
        row = self.make_conversation(patient=self.patient)
        message = self.add_message(row)
        conversation, changed = unlink_patient(row, actor=self.admin)
        self.assertTrue(changed)
        self.assertIsNone(conversation.patient)
        message.refresh_from_db()
        self.assertIsNone(message.patient)

    def test_unlink_unlinked_is_no_change(self):
        _, changed = unlink_patient(self.make_conversation(), actor=self.admin)
        self.assertFalse(changed)

    def test_bhw_cannot_unlink(self):
        row = self.make_conversation(owner=self.bhw, patient=self.patient)
        with self.assertRaises(PermissionDenied):
            unlink_patient(row, actor=self.bhw)
        row.refresh_from_db()
        self.assertEqual(row.patient, self.patient)
