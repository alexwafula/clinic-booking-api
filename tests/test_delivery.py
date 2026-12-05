from datetime import time
from unittest.mock import patch

import pytest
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
    response = client.get("/schema", HTTP_ACCEPT="application/vnd.oai.openapi+json")
    assert response.status_code == 200
    paths = response.json()["paths"]
    assert set(paths) == {
        "/appointments",
        "/appointments/{appointment_id}/cancel",
        "/appointments/{appointment_id}/reschedule",
        "/doctors/{doctor_id}/availability",
        "/patients/{patient_id}/appointments",
        "/health/live",
        "/health/ready",
    }
    assert "409" in paths["/appointments/{appointment_id}/reschedule"]["patch"]["responses"]
    assert "503" in paths["/health/ready"]["get"]["responses"]
    docs = client.get("/docs")
    assert docs.status_code == 200
    assert b"swagger-ui-bundle.js" in docs.content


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
