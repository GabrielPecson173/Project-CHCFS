from django.contrib import admin
from django.http import HttpRequest

from apps.appointments.models import Appointment, AppointmentType


class ReadOnlyAdmin(admin.ModelAdmin):
    """Read-only. Edits go through the API so audit rows are written."""

    def get_readonly_fields(self, request: HttpRequest, obj=None) -> list[str]:
        return [field.name for field in self.model._meta.fields]

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj=None) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj=None) -> bool:
        return False


@admin.register(AppointmentType)
class AppointmentTypeAdmin(ReadOnlyAdmin):
    list_display = ["name", "health_center", "duration_minutes", "is_active"]
    list_filter = ["health_center", "is_active"]
    list_select_related = ["health_center"]
    search_fields = ["name"]


@admin.register(Appointment)
class AppointmentAdmin(ReadOnlyAdmin):
    list_display = [
        "scheduled_at",
        "patient",
        "appointment_type",
        "status",
        "health_center",
    ]
    list_filter = ["health_center", "status"]
    list_select_related = ["patient", "appointment_type", "health_center"]
    search_fields = ["patient__first_name", "patient__last_name"]
    date_hierarchy = "scheduled_at"
