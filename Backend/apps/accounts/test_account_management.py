from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.health_centers.models import HealthCenter

STRONG_PASSWORD = "Tr0ub4dor-Lantern-91"
OTHER_STRONG_PASSWORD = "Vermilion-Quartz-5521"


def make_center(name: str, *, is_active: bool = True) -> HealthCenter:
    return HealthCenter.objects.create(
        name=name,
        barangay="Poblacion",
        municipality="Angeles",
        province="Pampanga",
        is_active=is_active,
    )


def make_user(
    username: str,
    role: str,
    center: HealthCenter | None,
    **extra,
) -> User:
    return User.objects.create_user(
        username=username,
        email=f"{username}@example.com",
        password=STRONG_PASSWORD,
        first_name=username.capitalize(),
        last_name="Tester",
        role=role,
        health_center=center,
        **extra,
    )


class AccountManagementBase(APITestCase):
    @classmethod
    def setUpTestData(cls) -> None:
        cls.center = make_center("North Center")
        cls.other_center = make_center("South Center")
        cls.closed_center = make_center("Closed Center", is_active=False)
        cls.sysadmin = make_user("sysadmin", User.Role.SYSTEM_ADMIN, None)
        cls.second_sysadmin = make_user("sysadmin2", User.Role.SYSTEM_ADMIN, None)
        cls.hc_admin = make_user("hcadmin", User.Role.HEALTH_CENTER_ADMIN, cls.center)
        cls.nurse = make_user("nurse", User.Role.NURSE_MIDWIFE, cls.center)
        cls.bhw = make_user("bhw", User.Role.BHW, cls.center)

    def setUp(self) -> None:
        self.client = APIClient()
        self.client.force_login(self.sysadmin)

    def login_as(self, user: User) -> None:
        self.client.force_login(user)

    def create_payload(self, **overrides) -> dict:
        payload = {
            "username": "newnurse",
            "email": "newnurse@example.com",
            "first_name": "New",
            "last_name": "Nurse",
            "role": User.Role.NURSE_MIDWIFE,
            "health_center": self.center.pk,
            "password": STRONG_PASSWORD,
        }
        return {**payload, **overrides}


class AccountPermissionTests(AccountManagementBase):
    def test_anonymous_denied(self) -> None:
        self.client.logout()
        for name, args in (
            ("accounts:account-list", ()),
            ("accounts:account-detail", (self.nurse.pk,)),
            ("health_centers:list", ()),
        ):
            response = self.client.get(reverse(name, args=args))
            self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN, name)

    def test_non_system_admin_roles_denied_everywhere(self) -> None:
        pk = self.nurse.pk
        reads = (
            reverse("accounts:account-list"),
            reverse("accounts:account-detail", args=[pk]),
            reverse("health_centers:list"),
        )
        writes = (
            ("post", reverse("accounts:account-list"), self.create_payload()),
            ("patch", reverse("accounts:account-detail", args=[pk]), {"first_name": "X"}),
            ("post", reverse("accounts:account-deactivate", args=[pk]), {}),
            ("post", reverse("accounts:account-reactivate", args=[pk]), {}),
            (
                "post",
                reverse("accounts:account-reset-password", args=[pk]),
                {"password": OTHER_STRONG_PASSWORD},
            ),
        )
        for actor in (self.hc_admin, self.nurse, self.bhw):
            self.login_as(actor)
            for url in reads:
                response = self.client.get(url)
                self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN, url)
            for method, url, body in writes:
                response = getattr(self.client, method)(url, body, format="json")
                self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN, url)
        self.assertFalse(User.objects.filter(username="newnurse").exists())
        self.nurse.refresh_from_db()
        self.assertTrue(self.nurse.is_active)

    def test_put_not_allowed(self) -> None:
        response = self.client.put(
            reverse("accounts:account-detail", args=[self.nurse.pk]),
            {"first_name": "X"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)


class AccountListTests(AccountManagementBase):
    def ids(self, **params) -> set[int]:
        response = self.client.get(reverse("accounts:account-list"), params)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        return {row["id"] for row in response.data["results"]}

    def test_paginated_and_includes_inactive_and_system_admins(self) -> None:
        self.bhw.is_active = False
        self.bhw.save(update_fields=["is_active"])
        response = self.client.get(reverse("accounts:account-list"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 5)
        self.assertEqual(
            self.ids(),
            {
                self.sysadmin.pk,
                self.second_sysadmin.pk,
                self.hc_admin.pk,
                self.nurse.pk,
                self.bhw.pk,
            },
        )

    def test_response_has_no_password(self) -> None:
        response = self.client.get(reverse("accounts:account-list"))
        for row in response.data["results"]:
            self.assertNotIn("password", row)
        detail = self.client.get(reverse("accounts:account-detail", args=[self.nurse.pk]))
        self.assertNotIn("password", detail.data)

    def test_filters(self) -> None:
        self.bhw.is_active = False
        self.bhw.save(update_fields=["is_active"])
        self.assertEqual(self.ids(role="bhw"), {self.bhw.pk})
        self.assertEqual(
            self.ids(role="nurse_midwife,bhw"), {self.nurse.pk, self.bhw.pk}
        )
        self.assertEqual(self.ids(is_active="false"), {self.bhw.pk})
        self.assertNotIn(self.bhw.pk, self.ids(is_active="true"))
        self.assertEqual(
            self.ids(health_center=self.center.pk),
            {self.hc_admin.pk, self.nurse.pk, self.bhw.pk},
        )
        self.assertEqual(self.ids(search="NURSE@example"), {self.nurse.pk})

    def test_invalid_filters_rejected(self) -> None:
        for params in ({"role": "doctor"}, {"is_active": "maybe"}, {"health_center": "x"}):
            response = self.client.get(reverse("accounts:account-list"), params)
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, params)

    def test_unknown_account_404(self) -> None:
        response = self.client.get(reverse("accounts:account-detail", args=[999999]))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


class AccountCreateTests(AccountManagementBase):
    def submit(self, **overrides):
        return self.client.post(
            reverse("accounts:account-list"),
            self.create_payload(**overrides),
            format="json",
        )

    def test_create_each_manageable_role(self) -> None:
        for index, role in enumerate(
            (User.Role.HEALTH_CENTER_ADMIN, User.Role.NURSE_MIDWIFE, User.Role.BHW)
        ):
            response = self.submit(
                username=f"person{index}",
                email=f"person{index}@example.com",
                role=role,
            )
            self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
            user = User.objects.get(pk=response.data["id"])
            self.assertEqual(user.role, role)
            self.assertEqual(user.health_center_id, self.center.pk)
            self.assertTrue(user.is_active)
            self.assertFalse(user.is_staff)
            self.assertFalse(user.is_superuser)

    def test_password_hashed_never_returned_never_audited(self) -> None:
        response = self.submit()
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertNotIn("password", response.data)
        self.assertNotIn(STRONG_PASSWORD, response.content.decode())
        user = User.objects.get(username="newnurse")
        self.assertNotEqual(user.password, STRONG_PASSWORD)
        self.assertTrue(user.password.startswith(("pbkdf2_", "argon2", "bcrypt", "scrypt")))
        self.assertTrue(user.check_password(STRONG_PASSWORD))
        log = AuditLog.objects.get(action=AuditLog.Action.CREATE, target_id=str(user.pk))
        self.assertEqual(log.actor_id, self.sysadmin.pk)
        self.assertEqual(log.target_type, "accounts.User")
        self.assertIn("password", log.changed_fields)
        self.assertNotIn(STRONG_PASSWORD, str(log.changed_fields))
        self.assertNotIn(user.password, str(log.changed_fields))

    def test_created_user_can_log_in(self) -> None:
        self.submit()
        client = APIClient()
        self.assertTrue(
            client.login(username="newnurse", password=STRONG_PASSWORD)
        )

    def test_system_admin_role_blocked(self) -> None:
        response = self.submit(role=User.Role.SYSTEM_ADMIN, health_center=None)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("role", response.data)
        self.assertFalse(User.objects.filter(username="newnurse").exists())

    def test_invalid_role_rejected(self) -> None:
        response = self.submit(role="doctor")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_health_center_required(self) -> None:
        payload = self.create_payload()
        del payload["health_center"]
        response = self.client.post(
            reverse("accounts:account-list"), payload, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("health_center", response.data)

    def test_health_center_must_exist_and_be_active(self) -> None:
        for value in (999999, self.closed_center.pk, None):
            response = self.submit(health_center=value)
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, value)
            self.assertIn("health_center", response.data)

    def test_duplicate_username_case_insensitive(self) -> None:
        response = self.submit(username="NURSE")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("username", response.data)

    def test_duplicate_email_case_insensitive(self) -> None:
        response = self.submit(email="NURSE@EXAMPLE.COM")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("email", response.data)

    def test_invalid_username_rejected(self) -> None:
        response = self.submit(username="bad name!")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("username", response.data)

    def test_names_required(self) -> None:
        for field in ("first_name", "last_name"):
            response = self.submit(**{field: ""})
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, field)
            self.assertIn(field, response.data)

    def test_weak_passwords_rejected(self) -> None:
        for password in ("short1A", "12345678901", "password", "newnurse1"):
            response = self.submit(password=password)
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, password)
            self.assertIn("password", response.data)
        self.assertFalse(User.objects.filter(username="newnurse").exists())

    def test_privilege_flags_ignored(self) -> None:
        response = self.submit(is_staff=True, is_superuser=True, is_active=False)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        user = User.objects.get(username="newnurse")
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertTrue(user.is_active)


class AccountUpdateTests(AccountManagementBase):
    def url(self, user: User | None = None) -> str:
        return reverse("accounts:account-detail", args=[(user or self.nurse).pk])

    def patch(self, body: dict, user: User | None = None):
        return self.client.patch(self.url(user), body, format="json")

    def test_update_fields_and_audit(self) -> None:
        response = self.patch(
            {
                "first_name": "Ana",
                "last_name": "Cruz",
                "email": "ana.cruz@example.com",
                "role": User.Role.BHW,
            }
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.nurse.refresh_from_db()
        self.assertEqual(self.nurse.first_name, "Ana")
        self.assertEqual(self.nurse.last_name, "Cruz")
        self.assertEqual(self.nurse.email, "ana.cruz@example.com")
        self.assertEqual(self.nurse.role, User.Role.BHW)
        log = AuditLog.objects.get(action=AuditLog.Action.UPDATE, target_id=str(self.nurse.pk))
        self.assertEqual(
            log.changed_fields, ["email", "first_name", "last_name", "role"]
        )
        self.assertNotIn("ana.cruz", str(log.changed_fields))

    def test_unchanged_values_write_no_audit(self) -> None:
        response = self.patch({"first_name": self.nurse.first_name})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(AuditLog.objects.filter(action=AuditLog.Action.UPDATE).exists())

    def test_health_center_immutable(self) -> None:
        response = self.patch({"health_center": self.other_center.pk})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("health_center", response.data)
        self.nurse.refresh_from_db()
        self.assertEqual(self.nurse.health_center_id, self.center.pk)

    def test_other_immutable_fields_rejected(self) -> None:
        for field, value in (
            ("username", "renamed"),
            ("is_active", False),
            ("password", OTHER_STRONG_PASSWORD),
        ):
            response = self.patch({field: value})
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, field)
            self.assertIn(field, response.data)
        self.nurse.refresh_from_db()
        self.assertEqual(self.nurse.username, "nurse")
        self.assertTrue(self.nurse.is_active)
        self.assertTrue(self.nurse.check_password(STRONG_PASSWORD))

    def test_cannot_promote_to_system_admin(self) -> None:
        response = self.patch({"role": User.Role.SYSTEM_ADMIN})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("role", response.data)
        self.nurse.refresh_from_db()
        self.assertEqual(self.nurse.role, User.Role.NURSE_MIDWIFE)

    def test_cannot_change_system_admin_account(self) -> None:
        for body in ({"role": User.Role.BHW}, {"first_name": "X"}):
            response = self.patch(body, self.second_sysadmin)
            self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN, body)
        self.second_sysadmin.refresh_from_db()
        self.assertEqual(self.second_sysadmin.role, User.Role.SYSTEM_ADMIN)
        self.assertEqual(self.second_sysadmin.first_name, "Sysadmin2")

    def test_cannot_edit_own_system_admin_account(self) -> None:
        response = self.patch({"role": User.Role.BHW}, self.sysadmin)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_duplicate_email_rejected_case_insensitive(self) -> None:
        response = self.patch({"email": "BHW@example.com"})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("email", response.data)

    def test_own_email_not_a_duplicate(self) -> None:
        response = self.patch({"email": "NURSE@example.com"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_blank_names_rejected(self) -> None:
        response = self.patch({"first_name": ""})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


class AccountDeactivateTests(AccountManagementBase):
    def deactivate(self, user: User):
        return self.client.post(
            reverse("accounts:account-deactivate", args=[user.pk]), format="json"
        )

    def test_deactivate_and_audit(self) -> None:
        response = self.deactivate(self.nurse)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(response.data["is_active"])
        self.nurse.refresh_from_db()
        self.assertFalse(self.nurse.is_active)
        log = AuditLog.objects.get(
            action=AuditLog.Action.DEACTIVATE, target_id=str(self.nurse.pk)
        )
        self.assertEqual(log.changed_fields, ["is_active"])
        self.assertEqual(log.actor_id, self.sysadmin.pk)

    def test_record_preserved(self) -> None:
        self.deactivate(self.nurse)
        self.assertTrue(User.objects.filter(pk=self.nurse.pk).exists())

    def test_deactivated_user_session_stops_working(self) -> None:
        victim = APIClient()
        victim.force_login(self.nurse)
        self.assertEqual(victim.get(reverse("accounts:me")).status_code, status.HTTP_200_OK)
        self.deactivate(self.nurse)
        self.assertEqual(
            victim.get(reverse("accounts:me")).status_code, status.HTTP_403_FORBIDDEN
        )

    def test_deactivated_user_cannot_log_in(self) -> None:
        self.deactivate(self.nurse)
        self.assertFalse(APIClient().login(username="nurse", password=STRONG_PASSWORD))

    def test_cannot_deactivate_self(self) -> None:
        response = self.deactivate(self.sysadmin)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.sysadmin.refresh_from_db()
        self.assertTrue(self.sysadmin.is_active)

    def test_cannot_deactivate_other_system_admin(self) -> None:
        response = self.deactivate(self.second_sysadmin)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.second_sysadmin.refresh_from_db()
        self.assertTrue(self.second_sysadmin.is_active)

    def test_already_inactive_rejected(self) -> None:
        self.deactivate(self.nurse)
        response = self.deactivate(self.nurse)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            AuditLog.objects.filter(action=AuditLog.Action.DEACTIVATE).count(), 1
        )

    def test_unknown_account_404(self) -> None:
        response = self.client.post(
            reverse("accounts:account-deactivate", args=[999999]), format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


class AccountReactivateTests(AccountManagementBase):
    def reactivate(self, user: User):
        return self.client.post(
            reverse("accounts:account-reactivate", args=[user.pk]), format="json"
        )

    def deactivate_nurse(self) -> None:
        self.nurse.is_active = False
        self.nurse.save(update_fields=["is_active"])

    def test_reactivate_and_audit(self) -> None:
        self.deactivate_nurse()
        response = self.reactivate(self.nurse)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data["is_active"])
        self.nurse.refresh_from_db()
        self.assertTrue(self.nurse.is_active)
        log = AuditLog.objects.get(action=AuditLog.Action.UPDATE, target_id=str(self.nurse.pk))
        self.assertEqual(log.changed_fields, ["is_active"])

    def test_already_active_rejected(self) -> None:
        response = self.reactivate(self.nurse)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_inactive_health_center_blocks_reactivation(self) -> None:
        stranded = make_user("stranded", User.Role.BHW, self.closed_center, is_active=False)
        response = self.reactivate(stranded)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        stranded.refresh_from_db()
        self.assertFalse(stranded.is_active)

    def test_system_admin_blocked(self) -> None:
        self.second_sysadmin.is_active = False
        self.second_sysadmin.save(update_fields=["is_active"])
        response = self.reactivate(self.second_sysadmin)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)


class AccountPasswordResetTests(AccountManagementBase):
    def reset(self, user: User, password: str = OTHER_STRONG_PASSWORD):
        return self.client.post(
            reverse("accounts:account-reset-password", args=[user.pk]),
            {"password": password},
            format="json",
        )

    def test_reset_hashes_returns_nothing_audits_field_name_only(self) -> None:
        response = self.reset(self.nurse)
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(response.content, b"")
        self.nurse.refresh_from_db()
        self.assertTrue(self.nurse.check_password(OTHER_STRONG_PASSWORD))
        self.assertFalse(self.nurse.check_password(STRONG_PASSWORD))
        self.assertNotEqual(self.nurse.password, OTHER_STRONG_PASSWORD)
        log = AuditLog.objects.get(action=AuditLog.Action.UPDATE, target_id=str(self.nurse.pk))
        self.assertEqual(log.changed_fields, ["password"])
        self.assertNotIn(OTHER_STRONG_PASSWORD, str(log.changed_fields))

    def test_reset_invalidates_target_sessions(self) -> None:
        victim = APIClient()
        victim.force_login(self.nurse)
        self.reset(self.nurse)
        self.assertEqual(
            victim.get(reverse("accounts:me")).status_code, status.HTTP_403_FORBIDDEN
        )

    def test_reset_keeps_actor_session(self) -> None:
        self.reset(self.nurse)
        self.assertEqual(
            self.client.get(reverse("accounts:account-list")).status_code,
            status.HTTP_200_OK,
        )

    def test_weak_password_rejected(self) -> None:
        for password in ("short1A", "12345678901", "password", "nurse123"):
            response = self.reset(self.nurse, password)
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, password)
            self.assertIn("password", response.data)
        self.nurse.refresh_from_db()
        self.assertTrue(self.nurse.check_password(STRONG_PASSWORD))

    def test_missing_password_rejected(self) -> None:
        response = self.client.post(
            reverse("accounts:account-reset-password", args=[self.nurse.pk]),
            {},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cannot_reset_own_password(self) -> None:
        response = self.reset(self.sysadmin)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_cannot_reset_other_system_admin(self) -> None:
        response = self.reset(self.second_sysadmin)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.second_sysadmin.refresh_from_db()
        self.assertTrue(self.second_sysadmin.check_password(STRONG_PASSWORD))

    def test_inactive_account_can_be_reset(self) -> None:
        self.nurse.is_active = False
        self.nurse.save(update_fields=["is_active"])
        response = self.reset(self.nurse)
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)


class HealthCenterListTests(AccountManagementBase):
    def test_lists_all_unpaginated(self) -> None:
        response = self.client.get(reverse("health_centers:list"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIsInstance(response.data, list)
        self.assertEqual(
            {row["name"] for row in response.data},
            {"North Center", "South Center", "Closed Center"},
        )
        closed = next(row for row in response.data if row["name"] == "Closed Center")
        self.assertFalse(closed["is_active"])
