from django.db.models import QuerySet
from rest_framework import generics

from apps.accounts.permissions import IsSystemAdmin
from apps.health_centers.models import HealthCenter
from apps.health_centers.selectors import health_center_list
from apps.health_centers.serializers import HealthCenterSerializer


class HealthCenterListView(generics.ListAPIView):
    """System admin only. Unpaginated, for the account health center picker."""

    permission_classes = [IsSystemAdmin]
    serializer_class = HealthCenterSerializer
    pagination_class = None

    def get_queryset(self) -> QuerySet[HealthCenter]:
        return health_center_list(self.request.user)
