import json
from datetime import UTC, datetime
from io import StringIO
from unittest.mock import patch
from uuid import UUID

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient
from rest_framework.throttling import ScopedRateThrottle

DOCTOR = "00000000-0000-4000-8001-000000000001"
PATIENT = "00000000-0000-4000-8002-000000000001"


@pytest.fixture
def demo(db):
    call_command("seed_demo", stdout=StringIO())
    return APIClient()


def test_versioned_booking_is_visible_at_both_paths(demo):
    now = datetime(2027, 1, 11, 5, tzinfo=UTC)
    with (
        patch("appointments.booking.now", return_value=now),
        patch("appointments.queries.now", return_value=now),
    ):
        upcoming = f"/patients/{PATIENT}/appointments"
        for starts_at in ("2027-01-11T06:00:00Z", "2027-01-11T06:30:00Z"):
            created = demo.post(
                "/api/v1/appointments",
                {"doctor_id": DOCTOR, "patient_id": PATIENT, "starts_at": starts_at},
                format="json",
            )
            assert created.status_code == 201, created.json()

        legacy = demo.get(upcoming).json()
        assert len(legacy) == 2
        assert demo.get(f"/api/v1{upcoming}").json() == legacy
        query = {"doctor_id": DOCTOR, "ordering": "-starts_at"}
        assert demo.get(f"/api/v1{upcoming}", query).json() == legacy[::-1]
        query["doctor_id"] = "00000000-0000-4000-8001-000000000002"
        assert demo.get(f"/api/v1{upcoming}", query).json() == []


def test_discovery_combines_id_filter_search_and_sort(demo):
    path = "/api/v1/doctors"
    doctors = demo.get(path).json()
    assert demo.get(path, {"ordering": "-name"}).json() == doctors[::-1]
    assert demo.get(path, {"search": "aCaCiA", "id": DOCTOR}).json() == [doctors[0]]
    assert demo.get(path, {"search": "Acacia", "id": doctors[1]["id"]}).json() == []
    assert demo.get("/api/v1/patients", {"search": "patient a"}).json() == [
        {"id": PATIENT, "name": "Demo Patient A"}
    ]


def test_invalid_query_has_field_details_and_a_loggable_request_id(demo):
    with patch("config.middleware.logger.info") as log:
        response = demo.get(
            f"/api/v1/doctors/{DOCTOR}/availability",
            {"date": "not-a-date"},
            HTTP_X_REQUEST_ID="client-supplied-id",
        )
    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "INVALID_INPUT"
    assert "date" in error["details"]
    assert error["hint"]
    request_id = response["X-Request-ID"]
    assert UUID(request_id).version == 4
    record = json.loads(log.call_args.args[1])
    assert record["request_id"] == request_id
    assert record["status"] == 400
    assert "availability" in record["route"]
    assert DOCTOR not in record["route"]
    assert "not-a-date" not in str(record)
    assert demo.get("/api/v1/health/live")["X-Request-ID"] != request_id


def test_authentication_can_protect_both_routes(demo, settings):
    settings.CLINIC_REQUIRE_AUTHENTICATION = True
    for path in ("/api/v1/patients", "/patients"):
        response = demo.get(path)
        assert response.status_code == 401
        assert response["WWW-Authenticate"] == "Token"
        assert "hint" in response.json()["error"]

    token = Token.objects.create(user=get_user_model().objects.create_user(username="reviewer"))
    assert demo.get("/api/v1/patients", HTTP_AUTHORIZATION=f"Token {token.key}").status_code == 200
    assert demo.get("/api/v1/patients", HTTP_AUTHORIZATION="Token invalid").status_code == 401
    assert demo.get("/api/v1/schema").status_code == 200
    assert demo.get("/api/v1/health/ready").status_code == 200


def test_throttles_share_limits_across_aliases_and_separate_reads_from_writes(demo, monkeypatch):
    monkeypatch.setattr(ScopedRateThrottle, "THROTTLE_RATES", {"read": "2/min", "write": "1/min"})
    assert demo.get("/doctors").status_code == 200
    assert demo.get("/api/v1/patients").status_code == 200
    read_limited = demo.get("/api/v1/doctors")
    assert read_limited.status_code == 429
    assert int(read_limited["Retry-After"]) > 0
    assert UUID(read_limited["X-Request-ID"]).version == 4
    assert read_limited.json()["error"]["code"] == "THROTTLED"
    assert "Retry-After" in read_limited.json()["error"]["hint"]
    assert demo.post("/api/v1/appointments", {}, format="json").status_code == 400
    assert demo.post("/appointments", {}, format="json").status_code == 429


def test_cors_enables_only_configured_origins(settings, demo):
    origin = "https://reviewer.example"
    settings.CORS_ALLOWED_ORIGINS = [origin]
    preflight = demo.options(
        "/api/v1/appointments",
        HTTP_ORIGIN=origin,
        HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST",
        HTTP_ACCESS_CONTROL_REQUEST_HEADERS="content-type,authorization",
    )
    assert preflight["Access-Control-Allow-Origin"] == origin
    assert "authorization" in preflight["Access-Control-Allow-Headers"]
    allowed = demo.get("/api/v1/doctors", HTTP_ORIGIN=origin)
    assert "X-Request-ID" in allowed["Access-Control-Expose-Headers"]
    assert "Retry-After" in allowed["Access-Control-Expose-Headers"]
    assert "Access-Control-Allow-Credentials" not in allowed
    denied = demo.get("/api/v1/doctors", HTTP_ORIGIN="https://other.example")
    assert "Access-Control-Allow-Origin" not in denied
