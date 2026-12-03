from django.urls import path

from apps.appointments import views

app_name = "appointments"

urlpatterns = [
    path("", views.AppointmentListCreateView.as_view(), name="list"),
    path("<int:pk>/", views.AppointmentDetailView.as_view(), name="detail"),
    path("<int:pk>/status/", views.AppointmentStatusView.as_view(), name="status"),
    path(
        "<int:pk>/reschedule/",
        views.AppointmentRescheduleView.as_view(),
        name="reschedule",
    ),
    path("types/", views.AppointmentTypeListCreateView.as_view(), name="type-list"),
    path(
        "types/<int:pk>/",
        views.AppointmentTypeDetailView.as_view(),
        name="type-detail",
    ),
]
