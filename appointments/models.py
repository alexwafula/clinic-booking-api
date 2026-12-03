from uuid import uuid4

from django.db import models

from .scheduling import SLOT_DURATION

DOCTOR_SLOT_CONSTRAINT = "one_booked_appointment_per_doctor_slot"
PATIENT_SLOT_CONSTRAINT = "one_booked_appointment_per_patient_slot"


class Doctor(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    name = models.CharField(max_length=120)


class Patient(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    name = models.CharField(max_length=120)


class WorkingPeriod(models.Model):
    doctor = models.ForeignKey(Doctor, on_delete=models.CASCADE, related_name="working_periods")
    weekday = models.PositiveSmallIntegerField(help_text="Monday is 0 and Sunday is 6.")
    start_time = models.TimeField()
    end_time = models.TimeField()

    class Meta:
        constraints = (
            models.CheckConstraint(
                condition=models.Q(weekday__lte=6), name="working_period_weekday_valid"
            ),
            models.CheckConstraint(
                condition=models.Q(start_time__lt=models.F("end_time")),
                name="working_period_end_after_start",
            ),
            models.UniqueConstraint(
                fields=["doctor", "weekday", "start_time"], name="working_period_start_unique"
            ),
        )


class Appointment(models.Model):
    class Status(models.TextChoices):
        BOOKED = "BOOKED", "Booked"
        CANCELLED = "CANCELLED", "Cancelled"

    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    doctor = models.ForeignKey(Doctor, on_delete=models.PROTECT, related_name="appointments")
    patient = models.ForeignKey(Patient, on_delete=models.PROTECT, related_name="appointments")
    starts_at = models.DateTimeField()
    status = models.CharField(max_length=9, choices=Status, default=Status.BOOKED)
    cancellation_reason = models.CharField(max_length=500, null=True, blank=True)
    version = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = (
            models.CheckConstraint(
                condition=models.Q(status__in=["BOOKED", "CANCELLED"]),
                name="appointment_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(version__gte=1), name="appointment_version_positive"
            ),
            models.UniqueConstraint(
                fields=["doctor", "starts_at"],
                condition=models.Q(status="BOOKED"),
                name=DOCTOR_SLOT_CONSTRAINT,
            ),
            models.UniqueConstraint(
                fields=["patient", "starts_at"],
                condition=models.Q(status="BOOKED"),
                name=PATIENT_SLOT_CONSTRAINT,
            ),
        )

    @property
    def ends_at(self):
        return self.starts_at + SLOT_DURATION
