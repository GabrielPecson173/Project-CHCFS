from django.urls import path

from apps.notifications import views

app_name = "notifications"

urlpatterns = [
    path("settings/", views.SystemSettingsView.as_view(), name="settings"),
    path("templates/", views.TemplateListView.as_view(), name="template-list"),
    path(
        "templates/<str:kind>/<str:channel>/<str:language>/",
        views.TemplateDetailView.as_view(),
        name="template-detail",
    ),
]
