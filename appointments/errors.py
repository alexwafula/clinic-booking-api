class BookingError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


ERROR_HINTS = {
    "INVALID_INPUT": "Correct the fields listed in error.details and retry.",
    "PARSE_ERROR": "Send valid JSON with Content-Type: application/json.",
    "DOCTOR_NOT_FOUND": "Use a doctor ID from GET /api/v1/doctors.",
    "PATIENT_NOT_FOUND": "Use a patient ID from GET /api/v1/patients.",
    "APPOINTMENT_NOT_FOUND": "Check the ID returned by booking or the upcoming appointments list.",
    "INVALID_SLOT_TIME": "Choose a date and time within the supported calendar range.",
    "OFF_GRID": "Use a start at :00 or :30 Nairobi time with zero seconds.",
    "SLOT_IN_PAST": "Choose a future slot from the doctor’s availability.",
    "INSUFFICIENT_NOTICE": "Choose a slot that meets the booking lead time.",
    "OUTSIDE_WORKING_HOURS": "Check the doctor’s availability for a working date.",
    "SLOT_ALREADY_BOOKED": "Refresh the doctor’s availability and choose a different slot.",
    "PATIENT_ALREADY_BOOKED": "Choose a time that does not overlap the patient’s appointments.",
    "APPOINTMENT_CANCELLED": "Book a new appointment if the patient still needs the visit.",
    "APPOINTMENT_ALREADY_STARTED": "Changes are allowed only before an appointment starts.",
    "STALE_VERSION": "Refresh the appointment and retry with its current version.",
    "NOT_AUTHENTICATED": "Send Authorization: Token followed by your provisioned API token.",
    "AUTHENTICATION_FAILED": "Check your API token or ask the operator to rotate it.",
    "THROTTLED": "Wait for the number of seconds in Retry-After before retrying.",
    "METHOD_NOT_ALLOWED": "Use the method listed for this path in the OpenAPI schema.",
    "UNSUPPORTED_MEDIA_TYPE": "Send a JSON body with Content-Type: application/json.",
}
