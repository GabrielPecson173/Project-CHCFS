from django.urls import path

from apps.patients import views

app_name = "patients"

urlpatterns = [
    path("", views.PatientListCreateView.as_view(), name="list"),
    path("<int:pk>/", views.PatientDetailView.as_view(), name="detail"),
    path(
        "<int:pk>/preferences/",
        views.PatientPreferenceView.as_view(),
        name="preferences",
    ),
]