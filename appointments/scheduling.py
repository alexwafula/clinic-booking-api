from __future__ import annotations

from datetime import datetime, time, timedelta
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

from django.conf import settings

from .errors import BookingError

if TYPE_CHECKING:
    from .models import Doctor

CLINIC_TIME_ZONE = ZoneInfo("Africa/Nairobi")
SLOT_DURATION = timedelta(minutes=30)


def on_half_hour(value: time) -> bool:
    return value.minute in (0, 30) and value.second == 0 and value.microsecond == 0


def has_booking_notice(starts_at: datetime, checked_at: datetime) -> bool:
    return starts_at - checked_at >= timedelta(minutes=settings.BOOKING_LEAD_MINUTES)


def validate_bookable_slot(doctor: Doctor, starts_at: datetime, now: datetime) -> None:
    try:
        local_start = starts_at.astimezone(CLINIC_TIME_ZONE)
        local_end = local_start + SLOT_DURATION
    except OverflowError as error:
        raise BookingError(
            "INVALID_SLOT_TIME", "The slot is outside the supported date range."
        ) from error
    if not on_half_hour(local_start.time()):
        raise BookingError("OFF_GRID", "Choose a start on the clinic's half-hour grid.")
    if starts_at < now:
        raise BookingError("SLOT_IN_PAST", "Choose a slot that has not started.")
    if not has_booking_notice(starts_at, now):
        lead_time = settings.BOOKING_LEAD_MINUTES
        raise BookingError(
            "INSUFFICIENT_NOTICE", f"Book at least {lead_time} minutes before the start."
        )

    if (
        local_end.date() == local_start.date()
        and doctor.working_periods.filter(
            weekday=local_start.weekday(),
            start_time__lte=local_start.time(),
            end_time__gte=local_end.time(),
        ).exists()
    ):
        return
    raise BookingError("OUTSIDE_WORKING_HOURS", "The slot must fit within the doctor's hours.")
