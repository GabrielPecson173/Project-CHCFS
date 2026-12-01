from django.db import models
from django.db.models.functions import Lower


class HealthCenter(models.Model):
    name = models.CharField(max_length=150)
    barangay = models.CharField(max_length=100)
    municipality = models.CharField("city or municipality", max_length=100)
    province = models.CharField(max_length=100)
    contact_number = models.CharField(max_length=30, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                Lower("name"),
                Lower("barangay"),
                Lower("municipality"),
                Lower("province"),
                name="health_centers_name_location_ci_unique",
            ),
        ]

    def __str__(self) -> str:
        return self.name
