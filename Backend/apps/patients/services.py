from datetime import date

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.health_centers.models import HealthCenter
from apps.patients.models import Patient, PatientCounter


def _issue_number(health_center: HealthCenter) -> int:
    PatientCounter.objects.get_or_create(health_center=health_center)
    counter = PatientCounter.objects.select_for_update().get(
        health_center=health_center
    )
    counter.last_number += 1
    counter.save(update_fields=["last_number"])
    return counter.last_number


@transaction.atomic
def create_patient(
    *,
    health_center: HealthCenter,
    full_name: str,
    date_of_birth: date,
    contact_number: str = "",
    email: str = "",
) -> Patient:
    full_name = full_name.strip()
    contact_number = contact_number.strip()
    email = email.strip().lower()

    errors: dict[str, str] = {}
    if not full_name:
        errors["full_name"] = "Full name is required."
    if date_of_birth > timezone.localdate():
        errors["date_of_birth"] = "Date of birth cannot be in the future."
    if not contact_number and not email:
        message = "Provide a contact number or an email address."
        errors["contact_number"] = message
        errors["email"] = message
    if errors:
        raise ValidationError(errors)

    patient = Patient(
        health_center=health_center,
        number=_issue_number(health_center),
        full_name=full_name,
        date_of_birth=date_of_birth,
        contact_number=contact_number,
        email=email,
    )
    patient.full_clean(validate_unique=False, validate_constraints=False)
    patient.save()
    return patient