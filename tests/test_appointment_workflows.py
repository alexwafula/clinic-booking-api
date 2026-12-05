from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from io import StringIO
from threading import Barrier
from uuid import uuid4

import pytest
from django.core.management import call_command
from django.db import connection, connections
from rest_framework.test import APIClient

from appointments.booking import cancel_appointment
from appointments.management.commands.seed_demo import demo_id
from appointments.models import Appointment

pytestmark = pytest.mark.django_db

DOCTOR = demo_id(1, 1)
OTHER_DOCTOR = demo_id(1, 2)
PATIENT = demo_id(2, 1)
OTHER_PATIENT = demo_id(2, 2)
DAY = "2026-12-04"
CLOCK = datetime(2026, 12, 4, 5, tzinfo=UTC)
START = CLOCK + timedelta(hours=1)
TARGET = START + timedelta(minutes=30)
TARGET_INPUT = f"{DAY}T09:30:00+03:00"
AVAILABILITY = f"/doctors/{DOCTOR}/availability"
UPCOMING = f"/patients/{PATIENT}/appointments"


@pytest.fixture(autouse=True)
def demo_data(monkeypatch):
    call_command("seed_demo", stdout=StringIO())
    monkeypatch.setattr("appointments.booking.now", lambda: CLOCK)
    monkeypatch.setattr("appointments.queries.now", lambda: CLOCK)


@pytest.fixture
def client():
    return APIClient()


@pytest.fixture
def appointment():
    return Appointment.objects.create(doctor_id=DOCTOR, patient_id=PATIENT, starts_at=START)


def appointment_url(appointment_id, action):
    return f"/appointments/{appointment_id}/{action}"


def booking_payload(*, patient=PATIENT, starts_at=START):
    return {
        "doctor_id": str(DOCTOR),
        "patient_id": str(patient),
        "starts_at": starts_at.isoformat(),
    }


def availability_starts(client):
    response = client.get(AVAILABILITY, {"date": DAY})
    assert response.status_code == 200
    return [slot["starts_at"] for slot in response.json()["slots"]]


def assert_error(response, status_code, code):
    assert response.status_code == status_code
    assert response.json()["error"]["code"] == code
    assert response.json()["error"]["message"]


def test_availability_respects_work_periods_and_reservations(client):
    Appointment.objects.create(doctor_id=DOCTOR, patient_id=PATIENT, starts_at=TARGET)
    Appointment.objects.create(
        doctor_id=DOCTOR,
        patient_id=OTHER_PATIENT,
        starts_at=START + timedelta(hours=1),
        status=Appointment.Status.CANCELLED,
    )

    response = client.get(AVAILABILITY, {"date": DAY})

    expected = [
        f"{DAY}T{time}:00Z"
        for time in (
            "06:00",
            "07:00",
            "07:30",
            "08:00",
            "08:30",
            "10:00",
            "10:30",
            "11:00",
            "11:30",
            "12:00",
            "12:30",
        )
    ]
    assert response.status_code == 200
    assert response.json() == {
        "doctor_id": str(DOCTOR),
        "date": DAY,
        "slots": [
            {
                "starts_at": start,
                "ends_at": (datetime.fromisoformat(start) + timedelta(minutes=30))
                .isoformat()
                .replace("+00:00", "Z"),
            }
            for start in expected
        ],
    }


@pytest.mark.parametrize(("seconds", "first_time"), [(0, "06:00"), (1, "06:30")])
def test_availability_includes_exact_lead_time(client, monkeypatch, seconds, first_time):
    monkeypatch.setattr("appointments.queries.now", lambda: CLOCK + timedelta(seconds=seconds))

    assert availability_starts(client)[0] == f"{DAY}T{first_time}:00Z"


def test_availability_uses_configured_lead_time(client, settings):
    settings.BOOKING_LEAD_MINUTES = 90

    assert availability_starts(client)[0] == f"{DAY}T06:30:00Z"


@pytest.mark.parametrize("day", ["2026-12-03", "2026-12-05", "0001-01-01"])
def test_availability_for_past_or_closed_day_is_empty(client, day):
    response = client.get(AVAILABILITY, {"date": day})

    assert response.status_code == 200
    assert response.json() == {"doctor_id": str(DOCTOR), "date": day, "slots": []}


def test_availability_uses_the_nairobi_date_and_has_no_booking_horizon(client, monkeypatch):
    monkeypatch.setattr("appointments.queries.now", lambda: datetime(2026, 12, 3, 22, tzinfo=UTC))

    assert availability_starts(client)[0] == f"{DAY}T06:00:00Z"
    far_future = client.get(AVAILABILITY, {"date": "9999-12-31"})
    assert far_future.status_code == 200
    assert far_future.json()["slots"][0]["starts_at"] == "9999-12-31T06:00:00Z"


@pytest.mark.parametrize(
    "date_query",
    [
        {},
        {"date": "2026-12-4"},
        {"date": "2026-02-30"},
        {"date": f"{DAY}T00:00:00Z"},
        {"date": "2026-W49-5"},
    ],
)
def test_availability_requires_an_iso_calendar_date(client, date_query):
    response = client.get(AVAILABILITY, date_query)

    assert_error(response, 400, "INVALID_INPUT")
    assert "date" in response.json()["error"]["details"]


def test_cancellation_trims_reason_releases_slot_and_rejects_repeat(client, appointment):
    assert f"{DAY}T06:00:00Z" not in availability_starts(client)
    url = appointment_url(appointment.pk, "cancel")

    response = client.patch(
        url, {"reason": "  Schedule changed  ", "expected_version": 1}, format="json"
    )

    assert response.status_code == 200
    assert response.json()["id"] == str(appointment.pk)
    assert response.json()["status"] == "CANCELLED"
    assert response.json()["version"] == 2
    assert response.json()["cancellation_reason"] == "Schedule changed"
    appointment.refresh_from_db()
    assert appointment.cancellation_reason == "Schedule changed"
    assert appointment.starts_at == START
    assert f"{DAY}T06:00:00Z" in availability_starts(client)

    repeat = client.patch(url, {"reason": "Another reason", "expected_version": 1}, format="json")
    assert_error(repeat, 409, "APPOINTMENT_CANCELLED")
    rebook = client.post("/appointments", booking_payload(), format="json")
    assert rebook.status_code == 201
    assert rebook.json()["id"] != str(appointment.pk)
    assert Appointment.objects.count() == 2


def test_cancel_rolls_back_if_an_error_occurs_after_the_update(appointment, monkeypatch):
    save = Appointment.save

    def save_then_fail(instance, *args, **kwargs):
        save(instance, *args, **kwargs)
        raise RuntimeError("simulated failure after write")

    monkeypatch.setattr(Appointment, "save", save_then_fail)
    with pytest.raises(RuntimeError, match="failure after write"):
        cancel_appointment(appointment_id=appointment.pk, reason="Change", expected_version=1)

    appointment.refresh_from_db()
    assert appointment.status == Appointment.Status.BOOKED
    assert appointment.cancellation_reason is None
    assert appointment.version == 1


@pytest.mark.parametrize("reason", ["", " \n ", "x" * 501, None, 12])
def test_cancellation_rejects_invalid_reasons(client, appointment, reason):
    response = client.patch(
        appointment_url(appointment.pk, "cancel"), {"reason": reason}, format="json"
    )

    assert_error(response, 400, "INVALID_INPUT")
    assert "reason" in response.json()["error"]["details"]
    appointment.refresh_from_db()
    assert (appointment.status, appointment.version) == (Appointment.Status.BOOKED, 1)


def test_cancellation_has_no_booking_notice_requirement(client, appointment, monkeypatch):
    monkeypatch.setattr("appointments.booking.now", lambda: START - timedelta(seconds=1))
    reason = "x" * 500

    response = client.patch(
        appointment_url(appointment.pk, "cancel"), {"reason": f"  {reason}  "}, format="json"
    )

    assert response.status_code == 200
    assert response.json()["cancellation_reason"] == reason


@pytest.mark.parametrize(
    ("action", "data"),
    [("cancel", {"reason": "Change"}), ("reschedule", {"starts_at": TARGET_INPUT})],
)
@pytest.mark.parametrize("seconds", [0, 1])
def test_started_appointment_cannot_be_modified(
    client, appointment, monkeypatch, action, data, seconds
):
    monkeypatch.setattr("appointments.booking.now", lambda: START + timedelta(seconds=seconds))

    response = client.patch(appointment_url(appointment.pk, action), data, format="json")

    assert_error(response, 400, "APPOINTMENT_ALREADY_STARTED")
    appointment.refresh_from_db()
    assert (appointment.starts_at, appointment.status, appointment.version) == (
        START,
        Appointment.Status.BOOKED,
        1,
    )


def test_reschedule_moves_the_same_booking_and_releases_the_original_slot(client, appointment):
    response = client.patch(
        appointment_url(appointment.pk, "reschedule"),
        {"starts_at": TARGET_INPUT, "expected_version": 1},
        format="json",
    )

    assert response.status_code == 200
    assert response.json()["id"] == str(appointment.pk)
    assert response.json()["doctor_id"] == str(DOCTOR)
    assert response.json()["patient_id"] == str(PATIENT)
    assert response.json()["starts_at"] == f"{DAY}T06:30:00Z"
    assert response.json()["ends_at"] == f"{DAY}T07:00:00Z"
    assert response.json()["version"] == 2
    appointment.refresh_from_db()
    assert appointment.starts_at == TARGET
    assert Appointment.objects.count() == 1
    original = availability_starts(client)
    assert f"{DAY}T06:00:00Z" in original
    assert f"{DAY}T06:30:00Z" not in original


def test_reschedule_same_instant_is_noop_but_requires_valid_notice(
    client, appointment, monkeypatch
):
    url = appointment_url(appointment.pk, "reschedule")
    payload = {"starts_at": f"{DAY}T09:00:00+03:00", "expected_version": 1}
    original_updated_at = appointment.updated_at

    assert client.patch(url, payload, format="json").status_code == 200
    appointment.refresh_from_db()
    assert (appointment.starts_at, appointment.version, appointment.updated_at) == (
        START,
        1,
        original_updated_at,
    )

    monkeypatch.setattr("appointments.booking.now", lambda: CLOCK + timedelta(seconds=1))
    assert_error(client.patch(url, payload, format="json"), 400, "INSUFFICIENT_NOTICE")


@pytest.mark.parametrize(
    ("target", "code"),
    [
        (f"{DAY}T09:30:00", "INVALID_INPUT"),
        (f"{DAY}T09:15:00+03:00", "OFF_GRID"),
        (f"{DAY}T09:30:01+03:00", "OFF_GRID"),
        (f"{DAY}T09:30:00.1+03:00", "OFF_GRID"),
        (f"{DAY}T08:30:00+03:00", "INSUFFICIENT_NOTICE"),
        (f"{DAY}T12:00:00+03:00", "OUTSIDE_WORKING_HOURS"),
    ],
)
def test_reschedule_reuses_booking_validation(client, appointment, target, code):
    response = client.patch(
        appointment_url(appointment.pk, "reschedule"), {"starts_at": target}, format="json"
    )

    assert_error(response, 400, code)
    appointment.refresh_from_db()
    assert (appointment.starts_at, appointment.version) == (START, 1)


@pytest.mark.parametrize(
    ("doctor", "patient", "code"),
    [
        (DOCTOR, OTHER_PATIENT, "SLOT_ALREADY_BOOKED"),
        (OTHER_DOCTOR, PATIENT, "PATIENT_ALREADY_BOOKED"),
    ],
)
def test_occupied_reschedule_target_rolls_back(client, appointment, doctor, patient, code):
    target = Appointment.objects.create(doctor_id=doctor, patient_id=patient, starts_at=TARGET)

    response = client.patch(
        appointment_url(appointment.pk, "reschedule"), {"starts_at": TARGET_INPUT}, format="json"
    )

    assert_error(response, 409, code)
    appointment.refresh_from_db()
    target.refresh_from_db()
    assert (appointment.starts_at, appointment.status, appointment.version) == (
        START,
        Appointment.Status.BOOKED,
        1,
    )
    assert (target.starts_at, target.status, target.version) == (
        TARGET,
        Appointment.Status.BOOKED,
        1,
    )
    assert Appointment.objects.count() == 2


@pytest.mark.parametrize(
    ("action", "data"),
    [("cancel", {"reason": "Change"}), ("reschedule", {"starts_at": TARGET_INPUT})],
)
@pytest.mark.parametrize("version", [0, -1, "1", 1.0, True, None])
def test_versions_must_be_positive_json_integers(client, appointment, action, data, version):
    response = client.patch(
        appointment_url(appointment.pk, action),
        {**data, "expected_version": version},
        format="json",
    )

    assert_error(response, 400, "INVALID_INPUT")
    assert "expected_version" in response.json()["error"]["details"]


@pytest.mark.parametrize(
    ("action", "data"),
    [("cancel", {"reason": "Change"}), ("reschedule", {"starts_at": TARGET_INPUT})],
)
def test_stale_version_preserves_the_appointment(client, appointment, action, data):
    response = client.patch(
        appointment_url(appointment.pk, action), {**data, "expected_version": 2}, format="json"
    )

    assert_error(response, 409, "STALE_VERSION")
    original_updated_at = appointment.updated_at
    appointment.refresh_from_db()
    assert (appointment.starts_at, appointment.status, appointment.version) == (
        START,
        Appointment.Status.BOOKED,
        1,
    )
    assert appointment.updated_at == original_updated_at


def test_cancelled_state_precedes_version_and_time_errors(client, appointment, monkeypatch):
    cancel = client.patch(
        appointment_url(appointment.pk, "cancel"), {"reason": "Change"}, format="json"
    )
    assert cancel.status_code == 200
    monkeypatch.setattr("appointments.booking.now", lambda: START)

    response = client.patch(
        appointment_url(appointment.pk, "reschedule"),
        {"starts_at": TARGET_INPUT, "expected_version": 1},
        format="json",
    )

    assert_error(response, 409, "APPOINTMENT_CANCELLED")


def test_upcoming_is_strictly_future_booked_and_chronological(client, appointment):
    later = Appointment.objects.create(doctor_id=DOCTOR, patient_id=PATIENT, starts_at=TARGET)
    soon = Appointment.objects.create(
        doctor_id=OTHER_DOCTOR, patient_id=PATIENT, starts_at=CLOCK + timedelta(minutes=30)
    )
    Appointment.objects.create(doctor_id=OTHER_DOCTOR, patient_id=PATIENT, starts_at=CLOCK)
    Appointment.objects.create(
        doctor_id=OTHER_DOCTOR, patient_id=PATIENT, starts_at=CLOCK - timedelta(minutes=30)
    )
    Appointment.objects.create(
        doctor_id=OTHER_DOCTOR,
        patient_id=PATIENT,
        starts_at=TARGET,
        status=Appointment.Status.CANCELLED,
    )
    Appointment.objects.create(
        doctor_id=DOCTOR, patient_id=OTHER_PATIENT, starts_at=TARGET + timedelta(hours=1)
    )

    response = client.get(UPCOMING)

    assert response.status_code == 200
    assert [item["id"] for item in response.json()] == [
        str(row.pk) for row in (soon, appointment, later)
    ]
    assert all(item["status"] == "BOOKED" for item in response.json())


def test_existing_patient_with_no_appointments_gets_empty_list(client):
    response = client.get(UPCOMING)

    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.parametrize(
    ("method", "route", "data", "field", "missing_code"),
    [
        ("get", "/doctors/{pk}/availability", {"date": DAY}, "doctor_id", "DOCTOR_NOT_FOUND"),
        ("get", "/patients/{pk}/appointments", {}, "patient_id", "PATIENT_NOT_FOUND"),
        (
            "patch",
            "/appointments/{pk}/cancel",
            {"reason": "Change"},
            "appointment_id",
            "APPOINTMENT_NOT_FOUND",
        ),
        (
            "patch",
            "/appointments/{pk}/reschedule",
            {"starts_at": TARGET_INPUT},
            "appointment_id",
            "APPOINTMENT_NOT_FOUND",
        ),
    ],
)
def test_identifiers_distinguish_invalid_and_missing(
    client, method, route, data, field, missing_code
):
    send = getattr(client, method)
    malformed = send(route.format(pk="bad-id"), data, format="json")
    missing = send(route.format(pk=uuid4()), data, format="json")

    assert_error(malformed, 400, "INVALID_INPUT")
    assert field in malformed.json()["error"]["details"]
    assert_error(missing, 404, missing_code)


def test_malformed_json_and_unsupported_method_use_error_envelope(client, appointment):
    url = appointment_url(appointment.pk, "cancel")

    assert_error(
        client.patch(url, '{"reason":', content_type="application/json"), 400, "PARSE_ERROR"
    )
    assert_error(client.get(url), 405, "METHOD_NOT_ALLOWED")


def concurrent_requests(*requests):
    assert connection.vendor == "postgresql"
    barrier = Barrier(len(requests), timeout=5)

    def send(request):
        method, url, data = request
        try:
            with connections["default"].cursor() as cursor:
                cursor.execute("SET lock_timeout = '3s'")
                cursor.execute("SET statement_timeout = '5s'")
            barrier.wait()
            response = getattr(APIClient(), method)(url, data, format="json")
            return response.status_code, response.json()
        finally:
            connections["default"].close()

    with ThreadPoolExecutor(max_workers=len(requests)) as executor:
        results = [executor.submit(send, request) for request in requests]
        return [result.result(timeout=12) for result in results]


@pytest.mark.django_db(transaction=True)
def test_competing_cancellations_only_update_once(appointment):
    url = appointment_url(appointment.pk, "cancel")
    results = concurrent_requests(
        ("patch", url, {"reason": "First reason"}),
        ("patch", url, {"reason": "Second reason"}),
    )
    assert sorted(result[0] for result in results) == [200, 409]
    winner, loser = sorted(results, key=lambda result: result[0])
    assert loser[1]["error"]["code"] == "APPOINTMENT_CANCELLED"
    appointment.refresh_from_db()
    assert (appointment.status, appointment.version) == (Appointment.Status.CANCELLED, 2)
    assert appointment.cancellation_reason == winner[1]["cancellation_reason"]


@pytest.mark.django_db(transaction=True)
def test_cancellation_and_reschedule_serialize_with_expected_version(appointment):
    cancel, reschedule = concurrent_requests(
        (
            "patch",
            appointment_url(appointment.pk, "cancel"),
            {"reason": "Change", "expected_version": 1},
        ),
        (
            "patch",
            appointment_url(appointment.pk, "reschedule"),
            {"starts_at": TARGET_INPUT, "expected_version": 1},
        ),
    )

    assert sorted([cancel[0], reschedule[0]]) == [200, 409]
    appointment.refresh_from_db()
    assert appointment.version == 2
    if cancel[0] == 200:
        assert reschedule[1]["error"]["code"] == "APPOINTMENT_CANCELLED"
        assert (appointment.status, appointment.starts_at) == (Appointment.Status.CANCELLED, START)
    else:
        assert cancel[1]["error"]["code"] == "STALE_VERSION"
        assert (appointment.status, appointment.starts_at) == (Appointment.Status.BOOKED, TARGET)


@pytest.mark.django_db(transaction=True)
def test_booking_and_reschedule_compete_for_the_target_slot(appointment):
    booking, reschedule = concurrent_requests(
        ("post", "/appointments", booking_payload(patient=OTHER_PATIENT, starts_at=TARGET)),
        ("patch", appointment_url(appointment.pk, "reschedule"), {"starts_at": TARGET_INPUT}),
    )

    assert (booking[0], reschedule[0]) in [(201, 409), (409, 200)]
    loser = reschedule if booking[0] == 201 else booking
    assert loser[1]["error"]["code"] == "SLOT_ALREADY_BOOKED"
    appointment.refresh_from_db()
    booked = Appointment.objects.filter(doctor_id=DOCTOR, status=Appointment.Status.BOOKED)
    assert booked.filter(starts_at=TARGET).count() == 1
    if reschedule[0] == 200:
        assert (appointment.starts_at, appointment.version) == (TARGET, 2)
        assert not booked.filter(starts_at=START).exists()
    else:
        assert (appointment.starts_at, appointment.version) == (START, 1)
