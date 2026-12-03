from datetime import UTC

from django.utils.dateparse import parse_datetime
from rest_framework import serializers

from .models import Appointment


class OffsetDateTimeField(serializers.DateTimeField):
    def to_internal_value(self, value):
        try:
            parsed = parse_datetime(value) if isinstance(value, str) else None
        except (ValueError, OverflowError):
            parsed = None
        if parsed is None:
            raise serializers.ValidationError("Enter a valid ISO 8601 timestamp.")
        if parsed.utcoffset() is None:
            raise serializers.ValidationError("Include a UTC offset or Z in the timestamp.")
        try:
            return parsed.astimezone(UTC)
        except OverflowError as error:
            raise serializers.ValidationError(
                "The timestamp is outside the supported range."
            ) from error


class BookingRequestSerializer(serializers.Serializer):
    doctor_id = serializers.UUIDField()
    patient_id = serializers.UUIDField()
    starts_at = OffsetDateTimeField()


class AppointmentSerializer(serializers.ModelSerializer):
    doctor_id = serializers.UUIDField(read_only=True)
    patient_id = serializers.UUIDField(read_only=True)
    ends_at = serializers.DateTimeField(read_only=True)

    class Meta:
        model = Appointment
        fields = (
            "id",
            "doctor_id",
            "patient_id",
            "starts_at",
            "ends_at",
            "status",
            "cancellation_reason",
            "version",
            "created_at",
            "updated_at",
        )
