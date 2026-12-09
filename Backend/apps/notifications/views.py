from django.core.exceptions import ValidationError as DjangoValidationError
from django.shortcuts import get_object_or_404
from rest_framework import generics, serializers
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.audit.services import record
from apps.follow_ups.selectors import follow_up_list
from apps.health_centers.models import HealthCenter
from apps.health_centers.selectors import health_center_list
from apps.notifications.actions import cancel_notification, retry_notification
from apps.notifications.inbox import mark_read, reply_to_message
from apps.notifications.manual import send_manual_message
from apps.notifications.defaults import DEFAULT_TEMPLATES
from apps.notifications.models import MessageTemplate, SystemSettings
from apps.notifications.read_state import mark_all_read, mark_notification_read
from apps.notifications.permissions import (
    CanManageNotifications,
    CanManageNotificationSettings,
    CanReadNotifications,
    CanSendManualMessages,
)
from apps.notifications.selectors import (
    get_settings,
    get_template,
    inbox_list,
    messageable_patients,
    notification_feed,
    notification_list,
    recent_failure_count,
    template_list,
    unread_notification_count,
)
from apps.notifications.serializers import (
    InboundMessageDetailSerializer,
    InboundMessageSerializer,
    InboxFilterSerializer,
    InboxReplySerializer,
    ManualMessageSerializer,
    NotificationFeedSerializer,
    NotificationFilterSerializer,
    NotificationSerializer,
    SystemSettingsSerializer,
    SystemSettingsWriteSerializer,
    TemplateSerializer,
    TemplateWriteSerializer,
)
from apps.notifications.services import save_settings, save_template


class ScopedView(APIView):
    """Scope from ?health_center=. Omitted: global (sysadmin) or own center."""

    permission_classes = [CanManageNotificationSettings]

    def get_scope(self) -> HealthCenter | None:
        user = self.request.user
        raw = self.request.query_params.get("health_center", "")
        if raw and not (raw.isascii() and raw.isdigit() and len(raw) <= 18):
            raise serializers.ValidationError({"health_center": "Invalid id."})

        if user.role == User.Role.SYSTEM_ADMIN:
            if not raw:
                return None
            return get_object_or_404(health_center_list(user), pk=int(raw))

        if user.health_center is None or (raw and int(raw) != user.health_center_id):
            raise PermissionDenied("You can only manage your own health center.")
        return user.health_center


class SystemSettingsView(ScopedView):
    http_method_names = ["get", "patch", "delete", "head", "options"]

    def respond(self, health_center: HealthCenter | None) -> Response:
        row, source = get_settings(health_center)
        return Response({**SystemSettingsSerializer(row).data, "source": source})

    def get(self, request: Request) -> Response:
        return self.respond(self.get_scope())

    def patch(self, request: Request) -> Response:
        health_center = self.get_scope()
        serializer = SystemSettingsWriteSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        try:
            row, created, changed = save_settings(
                health_center=health_center,
                updated_by=request.user,
                values=serializer.validated_data,
            )
        except DjangoValidationError as error:
            raise serializers.ValidationError(error.message_dict) from error
        if created or changed:
            record(
                request=request,
                action=AuditLog.Action.CREATE if created else AuditLog.Action.UPDATE,
                target=row,
                changed_fields=changed,
            )
        return self.respond(health_center)

    def delete(self, request: Request) -> Response:
        health_center = self.get_scope()
        row = SystemSettings.objects.filter(health_center=health_center).first()
        if row is not None:
            record(
                request=request,
                action=AuditLog.Action.DEACTIVATE,
                target=row,
            )
            row.delete()
        return self.respond(health_center)


class TemplateListView(ScopedView):
    http_method_names = ["get", "head", "options"]

    def get(self, request: Request) -> Response:
        items = template_list(self.get_scope())
        return Response(TemplateSerializer(items, many=True).data)


class TemplateDetailView(ScopedView):
    http_method_names = ["put", "delete", "options"]

    def get_key(self) -> dict[str, str]:
        key = {name: self.kwargs[name] for name in ("kind", "channel", "language")}
        if tuple(key.values()) not in DEFAULT_TEMPLATES:
            raise NotFound("Unknown template.")
        return key

    def respond(self, health_center: HealthCenter | None) -> Response:
        item = get_template(health_center, **self.get_key())
        return Response(TemplateSerializer(item).data)

    def put(self, request: Request, **kwargs: str) -> Response:
        key = self.get_key()
        health_center = self.get_scope()
        serializer = TemplateWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            row, created = save_template(
                health_center=health_center,
                updated_by=request.user,
                **key,
                **serializer.validated_data,
            )
        except DjangoValidationError as error:
            raise serializers.ValidationError(error.message_dict) from error
        record(
            request=request,
            action=AuditLog.Action.CREATE if created else AuditLog.Action.UPDATE,
            target=row,
            changed_fields=["subject", "body"],
        )
        return self.respond(health_center)

    def delete(self, request: Request, **kwargs: str) -> Response:
        key = self.get_key()
        health_center = self.get_scope()
        row = MessageTemplate.objects.filter(health_center=health_center, **key).first()
        if row is not None:
            record(request=request, action=AuditLog.Action.DEACTIVATE, target=row)
            row.delete()
        return self.respond(health_center)


class NotificationListView(generics.ListAPIView):
    permission_classes = [CanReadNotifications]
    serializer_class = NotificationSerializer

    def get_queryset(self):
        filters = NotificationFilterSerializer(data=self.request.query_params)
        filters.is_valid(raise_exception=True)
        return notification_list(self.request.user, **filters.validated_data)


class NotificationFeedView(generics.ListAPIView):
    permission_classes = [CanReadNotifications]
    serializer_class = NotificationFeedSerializer

    def get_queryset(self):
        return notification_feed(self.request.user)


class NotificationReadView(APIView):
    permission_classes = [CanReadNotifications]

    def post(self, request: Request, pk: int) -> Response:
        notification = get_object_or_404(notification_list(request.user), pk=pk)
        mark_notification_read(notification, user=request.user)
        return Response(status=204)


class NotificationReadAllView(APIView):
    permission_classes = [CanReadNotifications]

    def post(self, request: Request) -> Response:
        mark_all_read(request.user)
        return Response(status=204)


class AlertSummaryView(APIView):
    permission_classes = [CanReadNotifications]

    def get(self, request: Request) -> Response:
        user = request.user
        return Response(
            {
                "failed_notifications": recent_failure_count(user),
                "overdue_follow_ups": follow_up_list(user, overdue=True).count(),
                "escalated_follow_ups": follow_up_list(user, escalated=True).count(),
                "unread_messages": inbox_list(user, unread=True).count(),
                "unread_notifications": unread_notification_count(user),
            }
        )


class NotificationActionView(generics.GenericAPIView):
    permission_classes = [CanManageNotifications]
    serializer_class = NotificationSerializer
    action = None

    def get_queryset(self):
        return notification_list(self.request.user)

    def post(self, request: Request, pk: int) -> Response:
        notification = self.get_object()
        try:
            notification = self.action(notification)
        except DjangoValidationError as error:
            raise serializers.ValidationError({"detail": error.messages}) from error
        record(
            request=request,
            action=AuditLog.Action.UPDATE,
            target=notification,
            changed_fields=["status"],
        )
        return Response(
            self.get_serializer(self.get_queryset().get(pk=notification.pk)).data
        )


class NotificationRetryView(NotificationActionView):
    action = staticmethod(retry_notification)


class NotificationCancelView(NotificationActionView):
    action = staticmethod(cancel_notification)


class InboxListView(generics.ListAPIView):
    permission_classes = [CanReadNotifications]
    serializer_class = InboundMessageSerializer

    def get_queryset(self):
        filters = InboxFilterSerializer(data=self.request.query_params)
        filters.is_valid(raise_exception=True)
        return inbox_list(self.request.user, **filters.validated_data)


class InboxDetailView(generics.RetrieveAPIView):
    permission_classes = [CanReadNotifications]
    serializer_class = InboundMessageDetailSerializer

    def get_queryset(self):
        return inbox_list(self.request.user)


class InboxReadView(InboxDetailView):
    http_method_names = ["post", "options"]

    def post(self, request: Request, pk: int) -> Response:
        message = mark_read(self.get_object(), user=request.user)
        return Response(self.get_serializer(self.get_queryset().get(pk=message.pk)).data)


class InboxReplyView(generics.GenericAPIView):
    permission_classes = [CanManageNotifications]
    serializer_class = InboxReplySerializer

    def get_queryset(self):
        return inbox_list(self.request.user)

    def post(self, request: Request, pk: int) -> Response:
        message = self.get_object()
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            row = reply_to_message(
                message, body=serializer.validated_data["body"], user=request.user
            )
        except DjangoValidationError as error:
            raise serializers.ValidationError({"detail": error.messages}) from error
        record(
            request=request,
            action=AuditLog.Action.CREATE,
            target=row,
            changed_fields=["body"],
        )
        detail = InboundMessageDetailSerializer(self.get_queryset().get(pk=message.pk))
        return Response(detail.data, status=201)


class ManualMessageView(generics.GenericAPIView):
    """Staff writes one SMS or email to one patient. Goes through the queue."""

    permission_classes = [CanSendManualMessages]
    serializer_class = ManualMessageSerializer

    def post(self, request: Request) -> Response:
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        patient = get_object_or_404(
            messageable_patients(request.user), pk=data["patient"]
        )
        try:
            row = send_manual_message(
                patient=patient,
                channel=data["channel"],
                subject=data["subject"],
                body=data["body"],
                urgent=data["urgent"],
                reason=data["reason"],
                user=request.user,
            )
        except DjangoValidationError as error:
            detail = (
                error.message_dict
                if hasattr(error, "error_dict")
                else {"detail": error.messages}
            )
            raise serializers.ValidationError(detail) from error
        changed = ["body", "urgent_override", "override_reason"] if row.urgent_override else ["body"]
        record(
            request=request,
            action=AuditLog.Action.CREATE,
            target=row,
            changed_fields=changed,
        )
        return Response(
            NotificationSerializer(notification_list(request.user).get(pk=row.pk)).data,
            status=201,
        )
