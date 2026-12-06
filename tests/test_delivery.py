from datetime import time
from io import StringIO
from unittest.mock import patch

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import OperationalError
from rest_framework.test import APIClient

from appointments.management.commands.seed_demo import checked_hours
from appointments.scheduling import on_half_hour


@pytest.mark.parametrize(
    ("value", "valid"),
    [(time(9), True), (time(9, 30), True), (time(9, 29), False), (time(9, 30, 1), False)],
)
def test_half_hour_grid(value, valid):
    assert on_half_hour(value) is valid


def test_seed_accepts_touching_periods_and_rejects_overlap():
    assert checked_hours((("10:00", "11:00"), ("09:00", "10:00"))) == [
        (time(9), time(10)),
        (time(10), time(11)),
    ]
    with pytest.raises(CommandError, match="must not overlap"):
        checked_hours((("09:00", "10:30"), ("10:00", "11:00")))


def test_openapi_describes_the_public_booking_workflow():
    client = APIClient()
    response = client.get("/api/v1/schema", HTTP_ACCEPT="application/vnd.oai.openapi+json")
    assert response.status_code == 200
    legacy = client.get("/schema", HTTP_ACCEPT="application/vnd.oai.openapi+json")
    assert legacy.json() == response.json()
    paths = response.json()["paths"]
    assert set(paths) == {
        "/api/v1/appointments",
        "/api/v1/appointments/{appointment_id}/cancel",
        "/api/v1/appointments/{appointment_id}/reschedule",
        "/api/v1/doctors",
        "/api/v1/doctors/{doctor_id}/availability",
        "/api/v1/patients",
        "/api/v1/patients/{patient_id}/appointments",
        "/api/v1/health/live",
        "/api/v1/health/ready",
    }
    booking = paths["/api/v1/appointments"]["post"]
    assert booking["requestBody"]["content"]["application/json"]["examples"]
    rate_limit = booking["responses"]["429"]
    assert {"X-Request-ID", "Retry-After"} <= rate_limit["headers"].keys()
    assert "409" in paths["/api/v1/appointments/{appointment_id}/reschedule"]["patch"]["responses"]
    assert "503" in paths["/api/v1/health/ready"]["get"]["responses"]
    for path in ("/api/v1/docs", "/docs"):
        docs = client.get(path)
        assert docs.status_code == 200
        assert b"swagger-ui-bundle.js" in docs.content
        assert b"/api/v1/schema" in docs.content


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("path", "count", "first_name", "first_id"),
    [
        ("/doctors", 5, "Dr. Acacia", "00000000-0000-4000-8001-000000000001"),
        ("/patients", 3, "Demo Patient A", "00000000-0000-4000-8002-000000000001"),
    ],
)
def test_demo_discovery_is_read_only(path, count, first_name, first_id):
    call_command("seed_demo", stdout=StringIO())
    client = APIClient()
    response = client.get(path)
    assert response.status_code == 200
    rows = response.json()
    assert len(rows) == count
    assert rows[0] == {"id": first_id, "name": first_name}
    assert all(set(row) == {"id", "name"} for row in rows)
    assert client.post(path, {"name": "Demo"}, format="json").status_code == 405


@pytest.mark.django_db
def test_readiness_reports_the_running_revision(settings):
    settings.CLINIC_REVISION = "test-revision"
    ready = APIClient().get("/health/ready")
    assert ready.status_code == 200
    assert ready.json() == {"status": "ok", "revision": "test-revision"}


def test_liveness_survives_database_unavailability():
    client = APIClient()
    with patch("config.health.connection.cursor", side_effect=OperationalError("private detail")):
        assert client.get("/health/live").status_code == 200
        ready = client.get("/health/ready")
    assert ready.status_code == 503
    assert ready.json()["error"]["code"] == "DATABASE_UNAVAILABLE"
    assert b"private detail" not in ready.content
