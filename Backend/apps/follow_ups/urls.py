from django.urls import path

from apps.follow_ups import views

app_name = "follow_ups"

urlpatterns = [
    path("", views.FollowUpListCreateView.as_view(), name="list"),
    path("<int:pk>/", views.FollowUpDetailView.as_view(), name="detail"),
    path("<int:pk>/assign/", views.FollowUpAssignView.as_view(), name="assign"),
    path(
        "<int:pk>/attempts/",
        views.ContactAttemptCreateView.as_view(),
        name="attempts",
    ),
    path("<int:pk>/close/", views.FollowUpCloseView.as_view(), name="close"),
    path("<int:pk>/escalate/", views.FollowUpEscalateView.as_view(), name="escalate"),
    path(
        "<int:pk>/escalation/resolve/",
        views.FollowUpResolveEscalationView.as_view(),
        name="resolve-escalation",
    ),
]
