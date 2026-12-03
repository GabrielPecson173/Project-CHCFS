from typing import Final, Never

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.utils import timezone

from apps.accounts.models import User

MAX_CONTACT_ATTEMPTS: Final = 3
ESCALATION_ROLES: Final = frozenset(
    {User.Role.HEALTH_CENTER_ADMIN, User.Role.NURSE_MIDWIFE}
)
APPEND_ONLY_MESSAGE: Final = "Contact attempts cannot be changed or deleted."


def _is_active_member(user: User, health_center_id: int) -> bool:
    return user.is_active and user.health_center_id == health_center_id


class FollowUp(models.Model):
    """One per appointment. Never changes the appointment's status."""

    class ClosureReason(models.TextChoices):
        REACHED = "reached", "Patient reached"
        RESCHEDULED = "rescheduled", "Rescheduled"
        COMPLETED = "completed", "Appointment completed"
        CANCELLED = "cancelled", "Appointment cancelled"
        OTHER = "other", "Other"

    appointment = models.OneToOneField(
        "appointments.Appointment",
        on_delete=models.PROTECT,
        related_name="follow_up",
    )
    health_center = models.ForeignKey(
        "health_centers.HealthCenter",
        on_delete=models.PROTECT,
        related_name="follow_ups",
    )
    # Nurse/midwife responsible for initial follow-up.
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_follow_ups",
    )
    closed_at = models.DateTimeField(null=True, blank=True)
    closed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="closed_follow_ups",
    )
    closure_reason = models.CharField(max_length=20, choices=ClosureReason, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_follow_ups",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(
                fields=["health_center", "closed_at"],
                name="follow_up_center_closed_idx",
            ),
            models.Index(
                fields=["assigned_to", "closed_at"],
                name="follow_up_assignee_closed_idx",
            ),
        ]
        constraints = [
            # closed_by may become null if that user is deleted.
            models.CheckConstraint(
                condition=(
                    models.Q(
                        closed_at__isnull=True,
                        closed_by__isnull=True,
                        closure_reason="",
                    )
                    | (models.Q(closed_at__isnull=False) & ~models.Q(closure_reason=""))
                ),
                name="follow_ups_closure_consistent",
            ),
        ]

    def __str__(self) -> str:
        return f"Follow-up for appointment {self.appointment_id}"

    def clean(self) -> None:
        super().clean()
        self._validate_relations()

    def save(self, *args, **kwargs) -> None:
        self._validate_relations()
        super().save(*args, **kwargs)

    def _validate_relations(self) -> None:
        if self.appointment_id is None or self.health_center_id is None:
            return  # Required-field validation reports these.

        previous = (
            None
            if self._state.adding
            else FollowUp.objects.filter(pk=self.pk)
            .values("appointment_id", "health_center_id", "assigned_to_id", "closed_by_id")
            .get()
        )
        if previous and (
            previous["appointment_id"] != self.appointment_id
            or previous["health_center_id"] != self.health_center_id
        ):
            raise ValidationError("Appointment and health center cannot change.")

        appointment = self.appointment
        if not (
            self.health_center_id
            == appointment.health_center_id
            == appointment.patient.health_center_id
        ):
            raise ValidationError(
                {"health_center": "Must match the appointment and patient."}
            )

        # Checked only when set or changed. A later deactivated user must not
        # block closing the follow-up.
        if self.assigned_to_id is not None and (
            previous is None or previous["assigned_to_id"] != self.assigned_to_id
        ):
            assignee = self.assigned_to
            if not (
                _is_active_member(assignee, self.health_center_id)
                and assignee.role == User.Role.NURSE_MIDWIFE
            ):
                raise ValidationError(
                    {
                        "assigned_to": (
                            "Must be an active nurse/midwife of the same health center."
                        )
                    }
                )

        if self.closed_by_id is not None and (
            previous is None or previous["closed_by_id"] != self.closed_by_id
        ):
            closer = self.closed_by
            if not (
                _is_active_member(closer, self.health_center_id)
                and closer.role in ESCALATION_ROLES
            ):
                raise ValidationError(
                    {
                        "closed_by": (
                            "Must be an active nurse/midwife or admin of the "
                            "same health center."
                        )
                    }
                )


class AppendOnlyQuerySet(models.QuerySet):
    def update(self, **kwargs) -> Never:
        raise ValidationError(APPEND_ONLY_MESSAGE)

    def delete(self) -> Never:
        raise ValidationError(APPEND_ONLY_MESSAGE)

    def bulk_create(self, *args, **kwargs) -> Never:
        # Would skip save() and its checks.
        raise ValidationError("Create contact attempts one at a time.")

    def bulk_update(self, *args, **kwargs) -> Never:
        raise ValidationError(APPEND_ONLY_MESSAGE)


class ContactAttempt(models.Model):
    class Channel(models.TextChoices):
        SMS = "sms", "SMS"
        CALL = "call", "Call"

    class Outcome(models.TextChoices):
        REACHED = "reached", "Reached"
        NO_ANSWER = "no_answer", "No answer"
        UNREACHABLE = "unreachable", "Unreachable"
        WRONG_NUMBER = "wrong_number", "Wrong number"
        SMS_SENT_NO_REPLY = "sms_sent_no_reply", "SMS sent, no reply"

    follow_up = models.ForeignKey(
        FollowUp,
        on_delete=models.PROTECT,
        related_name="contact_attempts",
    )
    # Set by save().
    attempt_number = models.PositiveSmallIntegerField(editable=False)
    attempted_at = models.DateTimeField(default=timezone.now)
    channel = models.CharField(max_length=10, choices=Channel)
    outcome = models.CharField(max_length=20, choices=Outcome)
    # PROTECT: deleting a user must not rewrite history. Deactivate instead.
    staff = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="contact_attempts",
    )
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = AppendOnlyQuerySet.as_manager()

    class Meta:
        ordering = ["follow_up_id", "attempt_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["follow_up", "attempt_number"],
                name="contact_attempts_number_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    attempt_number__gte=1,
                    attempt_number__lte=MAX_CONTACT_ATTEMPTS,
                ),
                name="contact_attempts_number_range",
            ),
            models.CheckConstraint(
                condition=models.Q(channel__in=["sms", "call"]),
                name="contact_attempts_channel_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    outcome__in=[
                        "reached",
                        "no_answer",
                        "unreachable",
                        "wrong_number",
                        "sms_sent_no_reply",
                    ]
                ),
                name="contact_attempts_outcome_valid",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.follow_up_id} #{self.attempt_number} {self.outcome}"

    @property
    def is_successful(self) -> bool:
        return self.outcome == self.Outcome.REACHED

    def clean(self) -> None:
        super().clean()
        if self._state.adding and self.follow_up_id and self.staff_id:
            self._validate_new(self.follow_up)

    @transaction.atomic
    def save(self, *args, **kwargs) -> None:
        if not self._state.adding:
            raise ValidationError(APPEND_ONLY_MESSAGE)
        # Lock the parent so concurrent attempts are numbered one at a time.
        follow_up = FollowUp.objects.select_for_update().get(pk=self.follow_up_id)
        self._validate_new(follow_up)
        used = ContactAttempt.objects.filter(follow_up=follow_up).count()
        if used >= MAX_CONTACT_ATTEMPTS:
            raise ValidationError(
                f"Limit of {MAX_CONTACT_ATTEMPTS} contact attempts reached."
            )
        self.attempt_number = used + 1
        # Never overwrite an existing row, even if a primary key was supplied.
        kwargs["force_insert"] = True
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs) -> Never:
        raise ValidationError(APPEND_ONLY_MESSAGE)

    def _validate_new(self, follow_up: FollowUp) -> None:
        if follow_up.closed_at is not None:
            raise ValidationError({"follow_up": "Follow-up is closed."})
        if self.attempted_at > timezone.now():
            raise ValidationError({"attempted_at": "Cannot be in the future."})
        staff = self.staff
        allowed = _is_active_member(staff, follow_up.health_center_id) and (
            staff.role in ESCALATION_ROLES
            or (
                staff.role == User.Role.BHW
                and follow_up.appointment.patient.assigned_bhw_id == staff.pk
            )
        )
        if not allowed:
            raise ValidationError(
                {
                    "staff": (
                        "Must be active staff of the same health center. "
                        "BHWs only for assigned patients."
                    )
                }
            )


class Escalation(models.Model):
    """Manual flag for the health center admin. Resolved rows stay as history."""

    follow_up = models.ForeignKey(
        FollowUp,
        on_delete=models.PROTECT,
        related_name="escalations",
    )
    flagged_at = models.DateTimeField(default=timezone.now)
    flagged_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="flagged_escalations",
    )
    reason = models.TextField()
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="resolved_escalations",
    )
    resolution_notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-flagged_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["follow_up"],
                condition=models.Q(resolved_at__isnull=True),
                name="escalations_one_active_per_follow_up",
            ),
            models.CheckConstraint(
                condition=models.Q(reason__gt=""),
                name="escalations_reason_required",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(
                        resolved_at__isnull=True,
                        resolved_by__isnull=True,
                        resolution_notes="",
                    )
                    | models.Q(
                        resolved_at__isnull=False,
                        resolved_by__isnull=False,
                        resolved_at__gte=models.F("flagged_at"),
                    )
                ),
                name="escalations_resolution_consistent",
            ),
        ]

    def __str__(self) -> str:
        return f"Escalation for follow-up {self.follow_up_id}"

    def clean(self) -> None:
        super().clean()
        self._validate_rules()

    def save(self, *args, **kwargs) -> None:
        self._validate_rules()
        super().save(*args, **kwargs)

    def _validate_rules(self) -> None:
        if self.follow_up_id is None or self.flagged_by_id is None:
            return  # Required-field validation reports these.
        follow_up = self.follow_up
        if self._state.adding:
            if follow_up.closed_at is not None:
                raise ValidationError({"follow_up": "Follow-up is closed."})
            outcomes = list(follow_up.contact_attempts.values_list("outcome", flat=True))
            if (
                len(outcomes) < MAX_CONTACT_ATTEMPTS
                or ContactAttempt.Outcome.REACHED in outcomes
            ):
                raise ValidationError(
                    f"Escalation needs {MAX_CONTACT_ATTEMPTS} unsuccessful attempts."
                )
            self._validate_actor("flagged_by", self.flagged_by, follow_up)
        elif self.resolved_by_id is not None:
            stored = Escalation.objects.values_list("resolved_by_id", flat=True).get(
                pk=self.pk
            )
            if stored != self.resolved_by_id:
                self._validate_actor("resolved_by", self.resolved_by, follow_up)

    @staticmethod
    def _validate_actor(field: str, user: User, follow_up: FollowUp) -> None:
        if not (
            _is_active_member(user, follow_up.health_center_id)
            and user.role in ESCALATION_ROLES
        ):
            raise ValidationError(
                {
                    field: (
                        "Must be an active nurse/midwife or admin of the same "
                        "health center."
                    )
                }
            )
