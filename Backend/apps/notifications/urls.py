from django.urls import path

from apps.notifications import views, webhook_views

app_name = "notifications"

urlpatterns = [
    path("", views.NotificationListView.as_view(), name="list"),
    path("feed/", views.NotificationFeedView.as_view(), name="feed"),
    path("read-all/", views.NotificationReadAllView.as_view(), name="read-all"),
    path("<int:pk>/read/", views.NotificationReadView.as_view(), name="read"),
    path("summary/", views.AlertSummaryView.as_view(), name="summary"),
    path("inbox/", views.InboxListView.as_view(), name="inbox-list"),
    path("inbox/<int:pk>/", views.InboxDetailView.as_view(), name="inbox-detail"),
    path("inbox/<int:pk>/read/", views.InboxReadView.as_view(), name="inbox-read"),
    path("inbox/<int:pk>/reply/", views.InboxReplyView.as_view(), name="inbox-reply"),
    path("manual/", views.ManualMessageView.as_view(), name="manual"),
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
