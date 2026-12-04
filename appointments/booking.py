from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from uuid import UUID

from django.db import IntegrityError, transaction
from django.utils.timezone import now

from .errors import BookingError
from .models import (
    DOCTOR_SLOT_CONSTRAINT,
    PATIENT_SLOT_CONSTRAINT,
    Appointment,
)
from .queries import get_doctor, require_patient
from .scheduling import validate_bookable_slot


@contextmanager
def _atomic_slot_write() -> Iterator[None]:
    try:
        with transaction.atomic():
            yield
    except IntegrityError as error:
        # Translate only the two known conflicts after the write has rolled back.
        diag = getattr(error.__cause__, "diag", None)
        constraint = getattr(diag, "constraint_name", None)
        if constraint == DOCTOR_SLOT_CONSTRAINT:
            raise BookingError(
                "SLOT_ALREADY_BOOKED", "The selected slot is no longer available."
            ) from error
        if constraint == PATIENT_SLOT_CONSTRAINT:
            raise BookingError(
                "PATIENT_ALREADY_BOOKED", "The patient already has an appointment at this time."
            ) from error
        raise


def book_appointment(*, doctor_id: UUID, patient_id: UUID, starts_at: datetime) -> Appointment:
    doctor = get_doctor(doctor_id)
    require_patient(patient_id)
    validate_bookable_slot(doctor, starts_at, now())
    with _atomic_slot_write():
        return Appointment.objects.create(doctor=doctor, patient_id=patient_id, starts_at=starts_at)


def _lock_editable_appointment(
    appointment_id: UUID, expected_version: int | None
) -> tuple[Appointment, datetime]:
    appointment = Appointment.objects.select_for_update().filter(pk=appointment_id).first()
    if appointment is None:
        raise BookingError("APPOINTMENT_NOT_FOUND", "The selected appointment does not exist.")
    if appointment.status == Appointment.Status.CANCELLED:
        raise BookingError("APPOINTMENT_CANCELLED", "The appointment has already been cancelled.")
    if expected_version is not None and appointment.version != expected_version:
        raise BookingError("STALE_VERSION", "The appointment has changed. Use its current version.")
    checked_at = now()
    if appointment.starts_at <= checked_at:
        raise BookingError("APPOINTMENT_ALREADY_STARTED", "The appointment has already started.")
    return appointment, checked_at


@transaction.atomic
def cancel_appointment(
    *, appointment_id: UUID, reason: str, expected_version: int | None = None
) -> Appointment:
    appointment, _ = _lock_editable_appointment(appointment_id, expected_version)
    appointment.status = Appointment.Status.CANCELLED
    appointment.cancellation_reason = reason
    appointment.version += 1
    appointment.save(update_fields=("status", "cancellation_reason", "version", "updated_at"))
    return appointment


def reschedule_appointment(
    *, appointment_id: UUID, starts_at: datetime, expected_version: int | None = None
) -> Appointment:
    with _atomic_slot_write():
        appointment, checked_at = _lock_editable_appointment(appointment_id, expected_version)
        validate_bookable_slot(appointment.doctor, starts_at, checked_at)
        if starts_at == appointment.starts_at:
            return appointment

        appointment.starts_at = starts_at
        appointment.version += 1
        appointment.save(update_fields=("starts_at", "version", "updated_at"))
        return appointment
