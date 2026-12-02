from django.conf import settings
from django.db import models


class AppointmentType(models.Model):
    health_center = models.ForeignKey(
        "health_centers.HealthCenter",
        on_delete=models.PROTECT,
        related_name="appointment_types",
    )
    name = models.CharField(max_length=100)
    duration_minutes = models.PositiveSmallIntegerField(default=30)
    # Patient-facing prep instructions shown with the appointment.
    instructions = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["health_center_id", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["health_center", "name"],
                name="appointment_types_center_name_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(duration_minutes__gt=0),
                name="appointment_types_duration_positive",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.health_center_id}: {self.name}"


class Appointment(models.Model):
    class Status(models.TextChoices):
        SCHEDULED = "scheduled", "Scheduled"
        CONFIRMED = "confirmed", "Confirmed"
        COMPLETED = "completed", "Completed"
        MISSED = "missed", "Missed"
        CANCELLED = "cancelled", "Cancelled"
        RESCHEDULED = "rescheduled", "Rescheduled"

    patient = models.ForeignKey(
        "patients.Patient",
        on_delete=models.PROTECT,
        related_name="appointments",
    )
    # Copied from patient.health_center on create. Serializer enforces match.
    health_center = models.ForeignKey(
        "health_centers.HealthCenter",
        on_delete=models.PROTECT,
        related_name="appointments",
    )
    # Serializer enforces appointment_type.health_center == health_center.
    appointment_type = models.ForeignKey(
        AppointmentType,
        on_delete=models.PROTECT,
        related_name="appointments",
    )
    scheduled_at = models.DateTimeField()
    status = models.CharField(
        max_length=20,
        choices=Status,
        default=Status.SCHEDULED,
    )
    # Reschedule = new row. New row points to the old row, old row status
    # becomes RESCHEDULED.
    rescheduled_from = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reschedules",
    )
    # Active nurse_midwife or health_center_admin in same center.
    # Role + same-center rules are enforced in the write serializer.
    assigned_staff = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_appointments",
    )
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_appointments",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["scheduled_at", "id"]
        indexes = [
            models.Index(
                fields=["health_center", "scheduled_at"],
                name="appt_center_scheduled_idx",
            ),
            models.Index(
                fields=["patient", "scheduled_at"],
                name="appt_patient_scheduled_idx",
            ),
            models.Index(
                fields=["status", "scheduled_at"],
                name="appt_status_scheduled_idx",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(rescheduled_from=models.F("id")),
                name="appointments_not_rescheduled_from_self",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.patient_id} {self.scheduled_at:%Y-%m-%d %H:%M} {self.status}"
