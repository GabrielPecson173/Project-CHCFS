import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

KIND_CHOICES = [
    ("booking_notice", "Booking notice"),
    ("first_reminder", "First reminder"),
    ("second_reminder", "Second reminder"),
    ("reply", "Staff reply"),
    ("manual", "Manual message"),
]


class Migration(migrations.Migration):
    dependencies = [
        ("notifications", "0004_alter_messagetemplate_kind_alter_notification_kind_and_more"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AlterField(
            model_name="messagetemplate",
            name="kind",
            field=models.CharField(choices=KIND_CHOICES, max_length=20),
        ),
        migrations.AlterField(
            model_name="notification",
            name="kind",
            field=models.CharField(choices=KIND_CHOICES, max_length=20),
        ),
        migrations.AddField(
            model_name="notification",
            name="sent_by",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="+",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddField(
            model_name="notification",
            name="urgent_override",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="notification",
            name="override_reason",
            field=models.CharField(blank=True, max_length=255),
        ),
    ]
