from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from io import StringIO
from threading import Barrier
from uuid import uuid4

import pytest
from django.core.management import call_command
from django.db import connection, connections
from rest_framework.test import APIClient

from appointments.management.commands.seed_demo import demo_id
from appointments.models import Appointment, Doctor, Patient, WorkingPeriod

pytestmark = pytest.mark.django_db

FIRST_DOCTOR = str(demo_id(1, 1))
SECOND_DOCTOR = str(demo_id(1, 2))
FIRST_PATIENT = str(demo_id(2, 1))
SECOND_PATIENT = str(demo_id(2, 2))
SLOT = "2026-12-04T09:00:00+03:00"
SLOT_UTC = "2026-12-04T06:00:00Z"
CLOCK = datetime(2026, 12, 4, 5, tzinfo=UTC)
URL = "/appointments"


@pytest.fixture(autouse=True)
def demo_data(monkeypatch):
    call_command("seed_demo", stdout=StringIO())
    monkeypatch.setattr("appointments.booking.now", lambda: CLOCK)


def payload(doctor=FIRST_DOCTOR, patient=FIRST_PATIENT, starts_at=SLOT):
    return {"doctor_id": doctor, "patient_id": patient, "starts_at": starts_at}


@pytest.mark.parametrize("timestamp", [SLOT, SLOT_UTC])
def test_booking_persists_and_returns_utc(timestamp):
    response = APIClient().post(URL, payload(starts_at=timestamp), format="json")

    assert response.status_code == 201
    created = response.json()
    assert created["starts_at"] == SLOT_UTC
    assert created["ends_at"] == "2026-12-04T06:30:00Z"
    assert created["status"] == "BOOKED"
    assert created["version"] == 1
    assert created["cancellation_reason"] is None
    appointment = Appointment.objects.get(pk=created["id"])
    assert str(appointment.doctor_id) == FIRST_DOCTOR
    assert str(appointment.patient_id) == FIRST_PATIENT
    assert appointment.starts_at == datetime(2026, 12, 4, 6, tzinfo=UTC)


@pytest.mark.parametrize(
    ("timestamp", "code"),
    [
        ("2026-12-04T09:00:00", "INVALID_INPUT"),
        ("2026-12-04T09:15:00+03:00", "OFF_GRID"),
        ("2026-12-04T09:00:01+03:00", "OFF_GRID"),
        ("2026-12-04T09:00:00.000001+03:00", "OFF_GRID"),
        ("2026-12-04T12:00:00+03:00", "OUTSIDE_WORKING_HOURS"),
        ("2026-12-05T09:00:00+03:00", "OUTSIDE_WORKING_HOURS"),
        ("2026-12-04T07:30:00+03:00", "SLOT_IN_PAST"),
        ("2026-12-04T08:30:00+03:00", "INSUFFICIENT_NOTICE"),
    ],
)
def test_invalid_slots_do_not_write(timestamp, code):
    response = APIClient().post(URL, payload(starts_at=timestamp), format="json")

    assert response.status_code == 400
    assert response.json()["error"]["code"] == code
    assert not Appointment.objects.exists()


@pytest.mark.parametrize(("seconds", "status_code"), [(-1, 201), (0, 201), (1, 400)])
def test_one_hour_boundary(monkeypatch, seconds, status_code):
    monkeypatch.setattr("appointments.booking.now", lambda: CLOCK + timedelta(seconds=seconds))

    response = APIClient().post(URL, payload(), format="json")

    assert response.status_code == status_code


@pytest.mark.parametrize(
    ("missing", "code"), [("doctor_id", "DOCTOR_NOT_FOUND"), ("patient_id", "PATIENT_NOT_FOUND")]
)
def test_missing_records_are_404(missing, code):
    data = payload()
    data[missing] = str(uuid4())
    response = APIClient().post(URL, data, format="json")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == code


def test_malformed_json_returns_error_envelope():
    response = APIClient().post(URL, '{"doctor_id":', content_type="application/json")

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "PARSE_ERROR"


def test_launching_seed_again_preserves_existing_booking():
    client = APIClient()
    response = client.post(URL, payload(), format="json")
    assert response.status_code == 201
    original = response.json()["id"]
    period_count = WorkingPeriod.objects.count()

    call_command("seed_demo", stdout=StringIO())

    assert Doctor.objects.count() == 5
    assert Patient.objects.count() == 3
    assert WorkingPeriod.objects.count() == period_count
    assert Appointment.objects.get().id.hex == original.replace("-", "")
    conflict = client.post(URL, payload(patient=SECOND_PATIENT, starts_at=SLOT_UTC), format="json")
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "SLOT_ALREADY_BOOKED"


def test_cancelled_row_does_not_block_either_constraint():
    Appointment.objects.create(
        doctor_id=FIRST_DOCTOR,
        patient_id=FIRST_PATIENT,
        starts_at=datetime(2026, 12, 4, 6, tzinfo=UTC),
        status=Appointment.Status.CANCELLED,
        cancellation_reason="Demo cancellation",
    )

    response = APIClient().post(URL, payload(), format="json")

    assert response.status_code == 201
    assert Appointment.objects.filter(status=Appointment.Status.BOOKED).count() == 1
    assert Appointment.objects.filter(status=Appointment.Status.CANCELLED).count() == 1


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    ("competing", "code"),
    [
        (payload(patient=SECOND_PATIENT, starts_at=SLOT_UTC), "SLOT_ALREADY_BOOKED"),
        (payload(doctor=SECOND_DOCTOR, starts_at=SLOT_UTC), "PATIENT_ALREADY_BOOKED"),
    ],
)
def test_competing_requests_have_one_winner(competing, code):
    assert connection.vendor == "postgresql"
    barrier = Barrier(2, timeout=5)

    def post_in_worker(data):
        try:
            with connections["default"].cursor() as cursor:
                cursor.execute("SET lock_timeout = '3s'")
                cursor.execute("SET statement_timeout = '5s'")
            barrier.wait()
            response = APIClient().post(URL, data, format="json")
            return response.status_code, response.json()
        finally:
            connections["default"].close()

    with ThreadPoolExecutor(max_workers=2) as executor:
        requests = [executor.submit(post_in_worker, item) for item in (payload(), competing)]
        results = [request.result(timeout=12) for request in requests]

    assert sorted(result[0] for result in results) == [201, 409]
    conflict = next(body for status_code, body in results if status_code == 409)
    assert conflict["error"]["code"] == code
    assert Appointment.objects.filter(status=Appointment.Status.BOOKED).count() == 1
