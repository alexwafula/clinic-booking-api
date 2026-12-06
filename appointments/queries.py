from datetime import UTC, date, datetime
from uuid import UUID

from django.db.models import QuerySet
from django.utils.timezone import now

from .errors import BookingError
from .models import Appointment, Doctor, Patient
from .scheduling import CLINIC_TIME_ZONE, SLOT_DURATION, has_booking_notice


def get_doctor(doctor_id: UUID) -> Doctor:
    doctor = Doctor.objects.filter(pk=doctor_id).first()
    if doctor is None:
        raise BookingError("DOCTOR_NOT_FOUND", "The selected doctor does not exist.")
    return doctor


def require_patient(patient_id: UUID) -> None:
    if not Patient.objects.filter(pk=patient_id).exists():
        raise BookingError("PATIENT_NOT_FOUND", "The selected patient does not exist.")


def available_slots(doctor_id: UUID, day: date) -> list[datetime]:
    doctor = get_doctor(doctor_id)
    checked_at = now()
    if day < checked_at.astimezone(CLINIC_TIME_ZONE).date():
        return []

    candidates = []
    periods = doctor.working_periods.filter(weekday=day.weekday()).order_by("start_time")
    for period in periods:
        starts_at = datetime.combine(day, period.start_time, tzinfo=CLINIC_TIME_ZONE)
        ends_at = datetime.combine(day, period.end_time, tzinfo=CLINIC_TIME_ZONE)
        while ends_at - starts_at >= SLOT_DURATION:
            utc_start = starts_at.astimezone(UTC)
            if has_booking_notice(utc_start, checked_at):
                candidates.append(utc_start)
            starts_at += SLOT_DURATION

    occupied = set(
        doctor.appointments.filter(
            status=Appointment.Status.BOOKED, starts_at__in=candidates
        ).values_list("starts_at", flat=True)
    )
    return [starts_at for starts_at in candidates if starts_at not in occupied]


def upcoming_appointments(
    patient_id: UUID, doctor_id: UUID | None = None, ordering: str = "starts_at"
) -> QuerySet[Appointment]:
    require_patient(patient_id)
    appointments = Appointment.objects.filter(
        patient_id=patient_id, status=Appointment.Status.BOOKED, starts_at__gt=now()
    )
    if doctor_id is not None:
        appointments = appointments.filter(doctor_id=doctor_id)
    return appointments.order_by(ordering)
