from django.contrib.auth.models import AnonymousUser
from django.db.models import QuerySet

from apps.accounts.models import User
from apps.accounts.selectors import scope_to_health_center
from apps.health_centers.models import HealthCenter


def health_center_list(user: User | AnonymousUser) -> QuerySet[HealthCenter]:
    return scope_to_health_center(HealthCenter.objects.all(), user, lookup="id")