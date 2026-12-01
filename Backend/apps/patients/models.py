from django.db import models


class PatientCounter(models.Model):
    """Last issued patient number per health center. Lock row to issue next."""

    health_center = models.OneToOneField(
        "health_centers.HealthCenter",
        on_delete=models.PROTECT,
        related_name="patient_counter",
    )
    last_number = models.PositiveIntegerField(default=0)

    def __str__(self) -> str:
        return f"{self.health_center_id}: {self.last_number}"


class Patient(models.Model):
    health_center = models.ForeignKey(
        "health_centers.HealthCenter",
        on_delete=models.PROTECT,
        related_name="patients",
    )
    number = models.PositiveIntegerField(editable=False)
    full_name = models.CharField(max_length=150)
    date_of_birth = models.DateField()
    contact_number = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["health_center_id", "number"]
        constraints = [
            models.UniqueConstraint(
                fields=["health_center", "number"],
                name="patients_center_number_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(contact_number__gt="") | models.Q(email__gt=""),
                name="patients_contact_or_email_required",
            ),
        ]

    @property
    def patient_number(self) -> str:
        return f"{self.number:05d}"

    def __str__(self) -> str:
        return f"{self.patient_number} {self.full_name}"