from rest_framework import serializers

from apps.health_centers.models import HealthCenter


class HealthCenterSerializer(serializers.ModelSerializer):
    class Meta:
        model = HealthCenter
        fields = [
            "id",
            "name",
            "barangay",
            "municipality",
            "province",
            "is_active",
        ]
        read_only_fields = fields
