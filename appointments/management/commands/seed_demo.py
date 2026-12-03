from datetime import time
from uuid import UUID

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from appointments.models import Doctor, Patient, WorkingPeriod
from appointments.scheduling import on_half_hour

DOCTOR_SCHEDULES = (
    ("Dr. Acacia", range(5), (("09:00", "12:00"), ("13:00", "16:00"))),
    ("Dr. Baobab", range(5), (("08:30", "12:30"),)),
    ("Dr. Cedar", (0, 2, 4), (("10:00", "15:00"),)),
    ("Dr. Jacaranda", (1, 3, 5), (("08:00", "11:30"),)),
    ("Dr. Olive", range(5), (("12:00", "17:00"),)),
)
PATIENT_NAMES = ("Demo Patient A", "Demo Patient B", "Demo Patient C")


def demo_id(group: int, number: int) -> UUID:
    return UUID(f"00000000-0000-4000-800{group}-{number:012d}")


def checked_hours(hours: tuple) -> list[tuple[time, time]]:
    periods = sorted((time.fromisoformat(start), time.fromisoformat(end)) for start, end in hours)
    previous_end = None
    for start, end in periods:
        if not on_half_hour(start) or not on_half_hour(end) or start >= end:
            raise CommandError("Demo working periods must be on the half-hour grid and same day.")
        if previous_end is not None and start < previous_end:
            raise CommandError("Demo working periods must not overlap.")
        previous_end = end
    return periods


class Command(BaseCommand):
    help = "Seed five fictional doctors, their weekly schedules and three demo patients."

    @transaction.atomic
    def handle(self, *args, **options):
        for index, (name, weekdays, hours) in enumerate(DOCTOR_SCHEDULES, start=1):
            periods = checked_hours(hours)
            doctor, _ = Doctor.objects.get_or_create(id=demo_id(1, index), defaults={"name": name})
            for weekday in weekdays:
                for start, end in periods:
                    overlaps = doctor.working_periods.filter(
                        weekday=weekday, start_time__lt=end, end_time__gt=start
                    ).exclude(start_time=start, end_time=end)
                    if overlaps.exists():
                        raise CommandError(
                            f"The configured demo schedule overlaps for {doctor.name}."
                        )
                    WorkingPeriod.objects.get_or_create(
                        doctor=doctor,
                        weekday=weekday,
                        start_time=start,
                        defaults={"end_time": end},
                    )
            self.stdout.write(f"{doctor.name}: {doctor.id}")

        for index, name in enumerate(PATIENT_NAMES, start=1):
            patient, _ = Patient.objects.get_or_create(
                id=demo_id(2, index), defaults={"name": name}
            )
            self.stdout.write(f"{patient.name}: {patient.id}")
