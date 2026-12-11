# Generated for the CHCFS Hybrid Inbox Stage 1a schema.
import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


def create_default_sms_line(apps, schema_editor):
    SmsLine = apps.get_model("notifications", "SmsLine")
    SmsLine.objects.using(schema_editor.connection.alias).get_or_create(
        key="smsgate-default",
        defaults={
            "provider": "smsgate",
            "number": "",
            "health_center_id": None,
            "is_active": True,
        },
    )


class Migration(migrations.Migration):
    dependencies = [
        ("notifications", "0006_notification_reads"),
        ("health_centers", "0001_initial"),
        ("patients", "0004_patientpreference"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="SmsLine",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("key", models.CharField(max_length=50, unique=True)),
                ("provider", models.CharField(default="smsgate", max_length=20)),
                ("number", models.CharField(blank=True, max_length=30)),
                ("is_active", models.BooleanField(default=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("health_center", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="sms_lines", to="health_centers.healthcenter")),
            ],
            options={"db_table": "sms_lines", "ordering": ["key"]},
        ),
        migrations.RunPython(create_default_sms_line, migrations.RunPython.noop),
        migrations.CreateModel(
            name="Conversation",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("channel", models.CharField(choices=[("sms", "SMS"), ("email", "Email")], default="sms", max_length=10)),
                ("contact_phone", models.CharField(blank=True, max_length=30)),
                ("contact_email", models.EmailField(blank=True, max_length=254)),
                ("subject", models.CharField(blank=True, max_length=150)),
                ("last_message_at", models.DateTimeField(blank=True, null=True)),
                ("last_preview", models.TextField(blank=True)),
                ("last_direction", models.CharField(blank=True, choices=[("inbound", "Inbound"), ("outbound", "Outbound")], max_length=10)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("assigned_to", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="assigned_conversations", to=settings.AUTH_USER_MODEL)),
                ("created_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="created_conversations", to=settings.AUTH_USER_MODEL)),
                ("health_center", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="conversations", to="health_centers.healthcenter")),
                ("line", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="conversations", to="notifications.smsline")),
                ("patient", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="conversations", to="patients.patient")),
            ],
            options={"db_table": "conversations", "ordering": ["-last_message_at", "-id"]},
        ),
        migrations.AddConstraint(
            model_name="conversation",
            constraint=models.UniqueConstraint(condition=models.Q(("channel", "sms")), fields=("line", "contact_phone"), name="conversations_line_phone_sms_unique"),
        ),
        migrations.AddIndex(
            model_name="conversation",
            index=models.Index(fields=["health_center", "assigned_to", "-last_message_at"], name="conversations_owner_idx"),
        ),
        migrations.AddIndex(
            model_name="conversation",
            index=models.Index(fields=["line", "channel", "-last_message_at"], name="conversations_line_idx"),
        ),
        migrations.CreateModel(
            name="ConversationTransfer",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("reason", models.CharField(max_length=255)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("conversation", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="transfers", to="notifications.conversation")),
                ("from_user", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+", to=settings.AUTH_USER_MODEL)),
                ("to_user", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+", to=settings.AUTH_USER_MODEL)),
                ("transferred_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+", to=settings.AUTH_USER_MODEL)),
            ],
            options={"db_table": "conversation_transfers", "ordering": ["created_at", "id"]},
        ),
        migrations.CreateModel(
            name="ConversationRead",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("last_read_at", models.DateTimeField(default=django.utils.timezone.now)),
                ("conversation", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="reads", to="notifications.conversation")),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="conversation_reads", to=settings.AUTH_USER_MODEL)),
            ],
            options={"db_table": "conversation_reads"},
        ),
        migrations.AddConstraint(
            model_name="conversationread",
            constraint=models.UniqueConstraint(fields=("user", "conversation"), name="conversation_reads_user_unique"),
        ),
        migrations.CreateModel(
            name="ConversationReview",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("reason", models.CharField(max_length=255)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("conversation", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="reviews", to="notifications.conversation")),
                ("reviewer", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="conversation_reviews", to=settings.AUTH_USER_MODEL)),
            ],
            options={"db_table": "conversation_reviews", "ordering": ["-created_at", "-id"]},
        ),
        migrations.AddField(
            model_name="notification",
            name="conversation",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="notifications", to="notifications.conversation"),
        ),
        migrations.AddField(
            model_name="inboundmessage",
            name="channel",
            field=models.CharField(choices=[("sms", "SMS"), ("email", "Email")], default="sms", max_length=10),
        ),
        migrations.AddField(
            model_name="inboundmessage",
            name="conversation",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="inbound_messages", to="notifications.conversation"),
        ),
    ]
