from datetime import datetime
from uuid import UUID

from django.db import IntegrityError, transaction
from django.utils.timezone import now

from .errors import BookingError
from .models import (
    DOCTOR_SLOT_CONSTRAINT,
    PATIENT_SLOT_CONSTRAINT,
    Appointment,
    Doctor,
    Patient,
)
from .scheduling import validate_bookable_slot


def book_appointment(*, doctor_id: UUID, patient_id: UUID, starts_at: datetime) -> Appointment:
    doctor = Doctor.objects.filter(pk=doctor_id).first()
    if doctor is None:
        raise BookingError("DOCTOR_NOT_FOUND", "The selected doctor does not exist.")
    if not Patient.objects.filter(pk=patient_id).exists():
        raise BookingError("PATIENT_NOT_FOUND", "The selected patient does not exist.")
    validate_bookable_slot(doctor, starts_at, now())

    try:
        with transaction.atomic():
            return Appointment.objects.create(
                doctor=doctor, patient_id=patient_id, starts_at=starts_at
            )
    except IntegrityError as error:
        # PostgreSQL decides which concurrent booking can commit. Map only the
        # two known constraints after the failed transaction has rolled back.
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
