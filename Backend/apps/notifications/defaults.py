"""Built-in wording. Used when no saved template exists."""

from typing import Final, NamedTuple


class Wording(NamedTuple):
    subject: str
    body: str


DEFAULT_TEMPLATES: Final[dict[tuple[str, str, str], Wording]] = {
    ("booking_notice", "sms", "en"): Wording(
        "",
        "Hi {first_name}, your {appointment_type} appointment at {health_center} "
        "is booked on {date} at {time}.",
    ),
    ("booking_notice", "sms", "fil"): Wording(
        "",
        "Hi {first_name}, naka-iskedyul ang iyong {appointment_type} sa "
        "{health_center} sa {date}, {time}.",
    ),
    ("booking_notice", "email", "en"): Wording(
        "Appointment booked: {date}",
        "Hi {patient_name},\n\n"
        "Your {appointment_type} appointment at {health_center} is booked on "
        "{date} at {time}.\n\n"
        "{instructions}\n\n"
        "{health_center} {center_contact}",
    ),
    ("booking_notice", "email", "fil"): Wording(
        "Naka-iskedyul na appointment: {date}",
        "Hi {patient_name},\n\n"
        "Naka-iskedyul ang iyong {appointment_type} sa {health_center} sa "
        "{date}, {time}.\n\n"
        "{instructions}\n\n"
        "{health_center} {center_contact}",
    ),
    ("first_reminder", "sms", "en"): Wording(
        "",
        "Reminder: {first_name}, you have a {appointment_type} appointment at "
        "{health_center} on {date} at {time}.",
    ),
    ("first_reminder", "sms", "fil"): Wording(
        "",
        "Paalala: {first_name}, may {appointment_type} ka sa {health_center} sa "
        "{date}, {time}.",
    ),
    ("first_reminder", "email", "en"): Wording(
        "Appointment reminder: {date}",
        "Hi {patient_name},\n\n"
        "This is a reminder of your {appointment_type} appointment at "
        "{health_center} on {date} at {time}.\n\n"
        "{instructions}\n\n"
        "{health_center} {center_contact}",
    ),
    ("first_reminder", "email", "fil"): Wording(
        "Paalala sa appointment: {date}",
        "Hi {patient_name},\n\n"
        "Paalala para sa iyong {appointment_type} sa {health_center} sa "
        "{date}, {time}.\n\n"
        "{instructions}\n\n"
        "{health_center} {center_contact}",
    ),
    ("second_reminder", "sms", "en"): Wording(
        "",
        "Reminder: {first_name}, your {appointment_type} appointment at "
        "{health_center} is coming soon: {date} at {time}.",
    ),
    ("second_reminder", "sms", "fil"): Wording(
        "",
        "Paalala: {first_name}, malapit na ang iyong {appointment_type} sa "
        "{health_center}: {date}, {time}.",
    ),
    ("second_reminder", "email", "en"): Wording(
        "Upcoming appointment: {date}",
        "Hi {patient_name},\n\n"
        "Your {appointment_type} appointment at {health_center} is coming soon: "
        "{date} at {time}.\n\n"
        "{instructions}\n\n"
        "{health_center} {center_contact}",
    ),
    ("second_reminder", "email", "fil"): Wording(
        "Malapit na appointment: {date}",
        "Hi {patient_name},\n\n"
        "Malapit na ang iyong {appointment_type} sa {health_center}: "
        "{date}, {time}.\n\n"
        "{instructions}\n\n"
        "{health_center} {center_contact}",
    ),
}
