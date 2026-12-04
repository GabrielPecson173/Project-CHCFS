from django.contrib.auth import login, logout
from django.db.models import QuerySet
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from rest_framework import generics, status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.serializers import BaseSerializer
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from apps.accounts import services
from apps.accounts.models import User
from apps.accounts.permissions import CanListStaff, IsSystemAdmin
from apps.accounts.selectors import account_list, staff_list
from apps.accounts.serializers import (
    AccountCreateSerializer,
    AccountFilterSerializer,
    AccountPasswordResetSerializer,
    AccountSerializer,
    AccountUpdateSerializer,
    LoginSerializer,
    StaffFilterSerializer,
    StaffSerializer,
    UserSerializer,
)
from apps.audit.models import AuditLog
from apps.audit.services import record


class LoginRateThrottle(AnonRateThrottle):
    scope = "login"
    rate = "5/min"


@method_decorator(ensure_csrf_cookie, name="dispatch")
class CsrfView(APIView):
    permission_classes = [AllowAny]

    def get(self, request: Request) -> Response:
        return Response(status=status.HTTP_204_NO_CONTENT)


@method_decorator(csrf_protect, name="dispatch")
class LoginView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [LoginRateThrottle]

    def post(self, request: Request) -> Response:
        serializer = LoginSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        login(request, user)
        record(request=request, action=AuditLog.Action.LOGIN, target=user)
        return Response(UserSerializer(user).data)


class LogoutView(APIView):
    def post(self, request: Request) -> Response:
        record(request=request, action=AuditLog.Action.LOGOUT, target=request.user)
        logout(request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    def get(self, request: Request) -> Response:
        return Response(UserSerializer(request.user).data)


class StaffListView(generics.ListAPIView):
    """Active staff in the user's scope, for assignee pickers."""

    permission_classes = [CanListStaff]
    serializer_class = StaffSerializer

    def get_queryset(self) -> QuerySet[User]:
        filters = StaffFilterSerializer(data=self.request.query_params)
        filters.is_valid(raise_exception=True)
        return staff_list(self.request.user, **filters.to_selector_kwargs())


class AccountListCreateView(generics.ListCreateAPIView):
    """System admin only. All accounts, and creation of non-system-admin ones."""

    permission_classes = [IsSystemAdmin]

    def get_serializer_class(self) -> type[BaseSerializer]:
        if self.request.method == "POST":
            return AccountCreateSerializer
        return AccountSerializer

    def get_queryset(self) -> QuerySet[User]:
        filters = AccountFilterSerializer(data=self.request.query_params)
        filters.is_valid(raise_exception=True)
        return account_list(self.request.user, **filters.to_selector_kwargs())

    def create(self, request: Request, *args, **kwargs) -> Response:
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response(AccountSerializer(user).data, status=status.HTTP_201_CREATED)


class AccountDetailView(generics.RetrieveUpdateAPIView):
    """System admin only. PATCH edits names, email, role. PUT is not offered."""

    permission_classes = [IsSystemAdmin]
    http_method_names = ["get", "patch", "head", "options"]

    def get_serializer_class(self) -> type[BaseSerializer]:
        if self.request.method == "PATCH":
            return AccountUpdateSerializer
        return AccountSerializer

    def get_queryset(self) -> QuerySet[User]:
        return account_list(self.request.user)

    def update(self, request: Request, *args, **kwargs) -> Response:
        account = self.get_object()
        services.ensure_manageable(account)
        serializer = AccountUpdateSerializer(
            account,
            data=request.data,
            partial=True,
            context=self.get_serializer_context(),
        )
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response(AccountSerializer(user).data)


class AccountActionView(APIView):
    permission_classes = [IsSystemAdmin]

    def get_account(self, request: Request, pk: int) -> User:
        return get_object_or_404(account_list(request.user), pk=pk)


class AccountDeactivateView(AccountActionView):
    def post(self, request: Request, pk: int) -> Response:
        account = self.get_account(request, pk)
        user = services.deactivate_account(request=request, user=account)
        return Response(AccountSerializer(user).data)


class AccountReactivateView(AccountActionView):
    def post(self, request: Request, pk: int) -> Response:
        account = self.get_account(request, pk)
        user = services.reactivate_account(request=request, user=account)
        return Response(AccountSerializer(user).data)


class AccountPasswordResetView(AccountActionView):
    def post(self, request: Request, pk: int) -> Response:
        account = self.get_account(request, pk)
        services.ensure_manageable(account)
        serializer = AccountPasswordResetSerializer(
            data=request.data,
            context={"account": account},
        )
        serializer.is_valid(raise_exception=True)
        services.reset_account_password(
            request=request,
            user=account,
            password=serializer.validated_data["password"],
        )
        return Response(status=status.HTTP_204_NO_CONTENT)
