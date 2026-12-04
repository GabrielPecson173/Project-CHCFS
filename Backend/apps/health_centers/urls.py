from django.urls import path

from apps.health_centers import views

app_name = "health_centers"

urlpatterns = [
    path("", views.HealthCenterListView.as_view(), name="list"),
]
