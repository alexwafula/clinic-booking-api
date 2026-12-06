from drf_spectacular.utils import OpenApiExample

DEMO_DOCTOR = "00000000-0000-4000-8001-000000000001"
DEMO_PATIENT = "00000000-0000-4000-8002-000000000001"
DEMO_DATE = "2027-01-11"
DEMO_START = f"{DEMO_DATE}T06:00:00Z"
DEMO_END = f"{DEMO_DATE}T06:30:00Z"

BOOKED = {
    "id": "384831ce-c748-49a0-b8a4-72df4780688a",
    "doctor_id": DEMO_DOCTOR,
    "patient_id": DEMO_PATIENT,
    "starts_at": DEMO_START,
    "ends_at": DEMO_END,
    "status": "BOOKED",
    "cancellation_reason": None,
    "version": 1,
    "created_at": "2027-01-04T08:00:00Z",
    "updated_at": "2027-01-04T08:00:00Z",
}

BOOK_REQUEST = OpenApiExample(
    "Book a free slot",
    description="Use a future slot from the availability response before sending the request.",
    value={"doctor_id": DEMO_DOCTOR, "patient_id": DEMO_PATIENT, "starts_at": DEMO_START},
    request_only=True,
)
BOOK_RESPONSE = OpenApiExample("Booked appointment", value=BOOKED, response_only=True)
CANCEL_REQUEST = OpenApiExample(
    "Cancel version one",
    value={"reason": "Schedule changed", "expected_version": 1},
    request_only=True,
)
CANCEL_RESPONSE = OpenApiExample(
    "Cancelled appointment",
    value={
        **BOOKED,
        "status": "CANCELLED",
        "cancellation_reason": "Schedule changed",
        "version": 2,
    },
    response_only=True,
)
RESCHEDULE_REQUEST = OpenApiExample(
    "Move to the next slot",
    value={"starts_at": DEMO_END, "expected_version": 1},
    request_only=True,
)
RESCHEDULE_RESPONSE = OpenApiExample(
    "Rescheduled appointment",
    value={**BOOKED, "starts_at": DEMO_END, "ends_at": f"{DEMO_DATE}T07:00:00Z", "version": 2},
    response_only=True,
)
AVAILABILITY_RESPONSE = OpenApiExample(
    "Available UTC slot",
    value={
        "doctor_id": DEMO_DOCTOR,
        "date": DEMO_DATE,
        "slots": [{"starts_at": DEMO_START, "ends_at": DEMO_END}],
    },
    response_only=True,
)
INVALID_DATE_RESPONSE = OpenApiExample(
    "Invalid date",
    value={
        "error": {
            "code": "INVALID_INPUT",
            "message": "Check the request details and try again.",
            "hint": "Correct the fields listed in error.details and retry.",
            "details": {"date": ["Enter a date in YYYY-MM-DD format."]},
        }
    },
    response_only=True,
    status_codes=["400"],
)
STALE_VERSION_RESPONSE = OpenApiExample(
    "Stale appointment version",
    value={
        "error": {
            "code": "STALE_VERSION",
            "message": "The appointment has changed. Use its current version.",
            "hint": "Refresh the appointment and retry with its current version.",
        }
    },
    response_only=True,
    status_codes=["409"],
)
DOCTOR_RESPONSE = OpenApiExample(
    "Demo doctor", value={"id": DEMO_DOCTOR, "name": "Dr. Acacia"}, response_only=True
)
PATIENT_RESPONSE = OpenApiExample(
    "Demo patient", value={"id": DEMO_PATIENT, "name": "Demo Patient A"}, response_only=True
)
