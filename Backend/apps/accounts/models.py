from django.contrib.auth.models import AbstractUser
from django.contrib.auth.models import UserManager as DjangoUserManager
from django.core.validators import RegexValidator
from django.db import models
from django.db.models.functions import Lower

username_validator = RegexValidator(
    regex=r"^[A-Za-z0-9._-]+\Z",
    message="Username allows only letters, numbers, dots, underscores, and hyphens.",
    code="invalid_username",
)


class UserManager(DjangoUserManager):
    def get_by_natural_key(self, username: str):
        return self.get(username__iexact=username)

    def create_superuser(
        self,
        username: str,
        email: str | None = None,
        password: str | None = None,
        **extra_fields,
    ):
        extra_fields.setdefault("role", self.model.Role.SYSTEM_ADMIN)
        return super().create_superuser(username, email, password, **extra_fields)


class User(AbstractUser):
    class Role(models.TextChoices):
        SYSTEM_ADMIN = "system_admin", "System Admin"
        HEALTH_CENTER_ADMIN = "health_center_admin", "Health Center Admin"
        NURSE_MIDWIFE = "nurse_midwife", "Nurse / Midwife"
        BHW = "bhw", "Barangay Health Worker"

    username = models.CharField(
        max_length=150,
        unique=True,
        validators=[username_validator],
        error_messages={"unique": "A user with that username already exists."},
    )
    email = models.EmailField("email address")
    role = models.CharField(max_length=32, choices=Role)
    health_center = models.ForeignKey(
        "health_centers.HealthCenter",
        on_delete=models.PROTECT,
        related_name="users",
        null=True,
        blank=True,
    )

    objects = UserManager()

    class Meta(AbstractUser.Meta):
        constraints = [
            models.UniqueConstraint(
                Lower("username"),
                name="accounts_user_username_ci_unique",
            ),
            models.UniqueConstraint(
                Lower("email"),
                name="accounts_user_email_ci_unique",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(role="system_admin")
                    | models.Q(health_center__isnull=False)
                ),
                name="accounts_user_center_required_unless_sysadmin",
            ),
        ]