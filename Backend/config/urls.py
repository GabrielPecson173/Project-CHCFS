from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/auth/", include("apps.accounts.urls")),
    path("api/v1/health-centers/", include("apps.health_centers.urls")),
    path("api/v1/patients/", include("apps.patients.urls")),
    path("api/v1/appointments/", include("apps.appointments.urls")),
    path("api/v1/follow-ups/", include("apps.follow_ups.urls")),
    path("api/v1/notifications/", include("apps.notifications.urls")),
]
