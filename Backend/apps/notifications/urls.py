from django.urls import path

from apps.notifications import views, webhook_views

app_name = "notifications"

urlpatterns = [
    path("", views.NotificationListView.as_view(), name="list"),
    path("summary/", views.AlertSummaryView.as_view(), name="summary"),
    path("<int:pk>/retry/", views.NotificationRetryView.as_view(), name="retry"),
    path("<int:pk>/cancel/", views.NotificationCancelView.as_view(), name="cancel"),
    path(
        "webhooks/smsgate/",
        webhook_views.SmsGateWebhookView.as_view(),
        name="webhook-smsgate",
    ),
    path(
        "webhooks/brevo/",
        webhook_views.BrevoWebhookView.as_view(),
        name="webhook-brevo",
    ),
    path("settings/", views.SystemSettingsView.as_view(), name="settings"),
    path("templates/", views.TemplateListView.as_view(), name="template-list"),
    path(
        "templates/<str:kind>/<str:channel>/<str:language>/",
        views.TemplateDetailView.as_view(),
        name="template-detail",
    ),
]
