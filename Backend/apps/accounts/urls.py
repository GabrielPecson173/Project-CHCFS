from django.urls import path

from apps.accounts import views

app_name = "accounts"

urlpatterns = [
    path("csrf/", views.CsrfView.as_view(), name="csrf"),
    path("login/", views.LoginView.as_view(), name="login"),
    path("logout/", views.LogoutView.as_view(), name="logout"),
    path("me/", views.MeView.as_view(), name="me"),
    path("staff/", views.StaffListView.as_view(), name="staff"),
    path("accounts/", views.AccountListCreateView.as_view(), name="account-list"),
    path(
        "accounts/<int:pk>/",
        views.AccountDetailView.as_view(),
        name="account-detail",
    ),
    path(
        "accounts/<int:pk>/deactivate/",
        views.AccountDeactivateView.as_view(),
        name="account-deactivate",
    ),
    path(
        "accounts/<int:pk>/reactivate/",
        views.AccountReactivateView.as_view(),
        name="account-reactivate",
    ),
    path(
        "accounts/<int:pk>/reset-password/",
        views.AccountPasswordResetView.as_view(),
        name="account-reset-password",
    ),
]
