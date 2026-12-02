from django.contrib import admin

from apps.patients.models import Patient


@admin.register(Patient)
class PatientAdmin(admin.ModelAdmin):
    """Read-only. Edits go through the API so audit rows are written."""

    list_display = [
        "patient_number",
        "full_name",
        "date_of_birth",
        "health_center",
        "is_active",
    ]
    list_filter = ["health_center", "is_active"]
    search_fields = ["first_name", "last_name", "contact_number", "email"]

    def get_readonly_fields(self, request, obj=None):
        return [field.name for field in self.model._meta.fields]

    def has_add_permission(self, request) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False

    def has_delete_permission(self, request, obj=None) -> bool:
        return False
