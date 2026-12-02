from django.conf import settings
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
    class Sex(models.TextChoices):
        MALE = "male", "Male"
        FEMALE = "female", "Female"

    health_center = models.ForeignKey(
        "health_centers.HealthCenter",
        on_delete=models.PROTECT,
        related_name="patients",
    )
    # One BHW per patient. BHW users only see patients assigned to them.
    # Role + same-center rules are enforced in PatientWriteSerializer.
    assigned_bhw = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_patients",
    )
    number = models.PositiveIntegerField(editable=False)
    first_name = models.CharField(max_length=100)
    middle_name = models.CharField(max_length=100, blank=True)
    last_name = models.CharField(max_length=100)
    suffix = models.CharField(max_length=20, blank=True)
    date_of_birth = models.DateField()
    sex = models.CharField(max_length=10, choices=Sex, blank=True)
    contact_number = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)
    address_line = models.CharField(max_length=200, blank=True)
    purok_sitio = models.CharField(max_length=100, blank=True)
    barangay = models.CharField(max_length=100, blank=True)
    emergency_contact_name = models.CharField(max_length=150, blank=True)
    emergency_contact_phone = models.CharField(max_length=30, blank=True)
    is_active = models.BooleanField(default=True)
    deactivated_at = models.DateTimeField(null=True, blank=True)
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

    @property
    def full_name(self) -> str:
        parts = [self.first_name, self.middle_name, self.last_name, self.suffix]
        return " ".join(part for part in parts if part)

    def __str__(self) -> str:
        return f"{self.patient_number} {self.full_name}"
