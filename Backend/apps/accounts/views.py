from django.contrib.auth import login, logout
from django.db.models import QuerySet
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from rest_framework import generics, status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.accounts.permissions import CanListStaff
from apps.accounts.selectors import staff_list
from apps.accounts.serializers import (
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
