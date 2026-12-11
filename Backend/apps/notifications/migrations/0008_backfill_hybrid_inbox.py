# Idempotent legacy inbox backfill. Keep this migration self-contained.
import re

from django.db import migrations


def _normalize_phone(value):
    value = (value or "").strip()
    cleaned = re.sub(r"[\s\-().]", "", value)
    match = re.fullmatch(r"(?:\+?63|0)?(9\d{9})", cleaned)
    return f"+63{match.group(1)}" if match else value[:30]


def _digits(value):
    return re.sub(r"\D", "", value or "")


def _owner_is_valid(user, center_id, patient):
    if (
        user is None
        or not user.is_active
        or center_id is None
        or user.health_center_id != center_id
        or user.role not in {"health_center_admin", "nurse_midwife", "bhw"}
    ):
        return False
    if user.role == "bhw":
        return patient is not None and patient.assigned_bhw_id == user.pk
    return True


def backfill_hybrid_inbox(apps, schema_editor):
    alias = schema_editor.connection.alias
    SmsLine = apps.get_model("notifications", "SmsLine")
    Conversation = apps.get_model("notifications", "Conversation")
    InboundMessage = apps.get_model("notifications", "InboundMessage")
    Notification = apps.get_model("notifications", "Notification")
    Patient = apps.get_model("patients", "Patient")
    User = apps.get_model("accounts", "User")
    AuditLog = apps.get_model("audit", "AuditLog")

    line, _ = SmsLine.objects.using(alias).get_or_create(
        key="smsgate-default",
        defaults={"provider": "smsgate", "number": "", "health_center_id": None, "is_active": True},
    )

    inbound_groups = {}
    for row in InboundMessage.objects.using(alias).all().order_by("received_at", "id"):
        phone = _normalize_phone(row.phone)
        if phone:
            inbound_groups.setdefault(phone, []).append(row)

    outbound_groups = {}
    outbound_rows = Notification.objects.using(alias).filter(
        channel="sms", kind__in=("manual", "reply")
    ).select_related("sent_by").order_by("created_at", "id")
    for row in outbound_rows:
        phone = _normalize_phone(row.recipient)
        if phone:
            outbound_groups.setdefault(phone, []).append(row)

    for phone, messages in inbound_groups.items():
        center_ids = {row.health_center_id for row in messages}
        center_id = next(iter(center_ids)) if len(center_ids) == 1 else None

        patient_ids = {row.patient_id for row in messages}
        patient_id = None
        if center_id is not None and len(patient_ids) == 1 and None not in patient_ids:
            suffix = _digits(phone)[-10:]
            matches = [
                patient
                for patient in Patient.objects.using(alias).filter(
                    health_center_id=center_id, is_active=True
                ).only("id", "contact_number")
                if suffix and _digits(patient.contact_number).endswith(suffix)
            ]
            existing_patient_id = next(iter(patient_ids))
            if len(matches) == 1 and matches[0].pk == existing_patient_id:
                patient_id = existing_patient_id

        conversation, created = Conversation.objects.using(alias).get_or_create(
            line_id=line.pk,
            channel="sms",
            contact_phone=phone,
            defaults={"health_center_id": center_id, "patient_id": patient_id},
        )

        # Existing conversation is authoritative on reruns; never relink its contact.
        for message in messages:
            if message.conversation_id != conversation.pk:
                InboundMessage.objects.using(alias).filter(pk=message.pk).update(
                    conversation_id=conversation.pk
                )

        notifications = outbound_groups.get(phone, [])
        outbound_owners = []
        timeline = [
            (message.received_at, "inbound", message.body)
            for message in messages
        ]
        for notification in notifications:
            if notification.conversation_id != conversation.pk:
                Notification.objects.using(alias).filter(pk=notification.pk).update(
                    conversation_id=conversation.pk
                )
            stamp = notification.sent_at or notification.created_at
            actor = notification.sent_by
            if notification.kind == "reply":
                audit = AuditLog.objects.using(alias).filter(
                    action="create",
                    target_type="notifications.Notification",
                    target_id=str(notification.pk),
                ).order_by("-created_at", "-id").first()
                actor = audit.actor if audit else None
                stamp = audit.created_at if audit else notification.created_at
            outbound_owners.append((stamp, notification.pk, actor))
            timeline.append((notification.sent_at or notification.created_at, "outbound", notification.body))

        if timeline:
            stamp, direction, preview = max(timeline, key=lambda item: item[0])
            if conversation.last_message_at is None or stamp >= conversation.last_message_at:
                Conversation.objects.using(alias).filter(pk=conversation.pk).update(
                    last_message_at=stamp,
                    last_direction=direction,
                    last_preview=preview,
                )

        if outbound_owners:
            first_actor = min(outbound_owners, key=lambda item: (item[0], item[1]))[2]
            latest_actor = max(outbound_owners, key=lambda item: (item[0], item[1]))[2]
            center_id = conversation.health_center_id
            linked_patient = None
            if conversation.patient_id:
                linked_patient = Patient.objects.using(alias).filter(pk=conversation.patient_id).first()
            updates = {}
            if conversation.created_by_id is None and _owner_is_valid(first_actor, center_id, linked_patient):
                updates["created_by_id"] = first_actor.pk
            if conversation.assigned_to_id is None and _owner_is_valid(latest_actor, center_id, linked_patient):
                updates["assigned_to_id"] = latest_actor.pk
            if updates:
                Conversation.objects.using(alias).filter(pk=conversation.pk).update(**updates)


class Migration(migrations.Migration):
    dependencies = [
        ("notifications", "0007_hybrid_inbox_schema"),
        ("audit", "0001_initial"),
        ("accounts", "0001_initial"),
        ("patients", "0004_patientpreference"),
    ]

    operations = [
        migrations.RunPython(backfill_hybrid_inbox, migrations.RunPython.noop),
    ]
