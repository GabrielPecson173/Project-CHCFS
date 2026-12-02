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
    first_name: str,
    last_name: str,
    date_of_birth: date,
    middle_name: str = "",
    suffix: str = "",
    sex: str = "",
    contact_number: str = "",
    email: str = "",
    address_line: str = "",
    purok_sitio: str = "",
    barangay: str = "",
    emergency_contact_name: str = "",
    emergency_contact_phone: str = "",
) -> Patient:
    first_name = first_name.strip()
    last_name = last_name.strip()
    contact_number = contact_number.strip()
    email = email.strip().lower()

    errors: dict[str, str] = {}
    if not first_name:
        errors["first_name"] = "First name is required."
    if not last_name:
        errors["last_name"] = "Last name is required."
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
        first_name=first_name,
        middle_name=middle_name.strip(),
        last_name=last_name,
        suffix=suffix.strip(),
        date_of_birth=date_of_birth,
        sex=sex,
        contact_number=contact_number,
        email=email,
        address_line=address_line.strip(),
        purok_sitio=purok_sitio.strip(),
        barangay=barangay.strip(),
        emergency_contact_name=emergency_contact_name.strip(),
        emergency_contact_phone=emergency_contact_phone.strip(),
    )
    patient.full_clean(validate_unique=False, validate_constraints=False)
    patient.save()
    return patient