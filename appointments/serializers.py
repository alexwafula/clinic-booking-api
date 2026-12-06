import re
from datetime import UTC

from django.utils.dateparse import parse_datetime
from rest_framework import serializers

from .models import Appointment


class DiscoveryQuerySerializer(serializers.Serializer):
    id = serializers.UUIDField(required=False, help_text="Return the record with this UUID.")
    search = serializers.CharField(
        max_length=100,
        required=False,
        help_text="Case-insensitive partial name search.",
    )
    ordering = serializers.ChoiceField(
        choices=["name", "-name", "id", "-id"],
        default="name",
        help_text="Use a leading minus for descending order.",
    )


class UpcomingQuerySerializer(serializers.Serializer):
    doctor_id = serializers.UUIDField(required=False)
    ordering = serializers.ChoiceField(choices=["starts_at", "-starts_at"], default="starts_at")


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


class CalendarDateField(serializers.DateField):
    def to_internal_value(self, value):
        if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
            raise serializers.ValidationError("Enter a date in YYYY-MM-DD format.")
        return super().to_internal_value(value)


class AvailabilityQuerySerializer(serializers.Serializer):
    date = CalendarDateField()


class SlotSerializer(serializers.Serializer):
    starts_at = serializers.DateTimeField()
    ends_at = serializers.DateTimeField()


class AvailabilitySerializer(serializers.Serializer):
    doctor_id = serializers.UUIDField()
    date = serializers.DateField()
    slots = SlotSerializer(many=True)


class DiscoverySerializer(serializers.Serializer):
    id = serializers.UUIDField(read_only=True)
    name = serializers.CharField(read_only=True)


class ApiErrorSerializer(serializers.Serializer):
    code = serializers.CharField()
    message = serializers.CharField()
    hint = serializers.CharField()
    details = serializers.JSONField(required=False)


class ApiErrorResponseSerializer(serializers.Serializer):
    error = ApiErrorSerializer()


class ExpectedVersionField(serializers.IntegerField):
    def to_internal_value(self, value):
        if type(value) is not int:
            self.fail("invalid")
        return super().to_internal_value(value)


class CancellationReasonField(serializers.CharField):
    def to_internal_value(self, value):
        if not isinstance(value, str):
            self.fail("invalid")
        return super().to_internal_value(value)


class CancellationRequestSerializer(serializers.Serializer):
    reason = CancellationReasonField(max_length=500)
    expected_version = ExpectedVersionField(required=False, min_value=1)


class RescheduleRequestSerializer(serializers.Serializer):
    starts_at = OffsetDateTimeField()
    expected_version = ExpectedVersionField(required=False, min_value=1)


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
