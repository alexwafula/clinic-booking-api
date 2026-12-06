from django.conf import settings
from django.http import JsonResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.authentication import TokenAuthentication
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import SAFE_METHODS, AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView, exception_handler

from .booking import book_appointment, cancel_appointment, reschedule_appointment
from .errors import ERROR_HINTS, BookingError
from .examples import (
    AVAILABILITY_RESPONSE,
    BOOK_REQUEST,
    BOOK_RESPONSE,
    CANCEL_REQUEST,
    CANCEL_RESPONSE,
    DOCTOR_RESPONSE,
    INVALID_DATE_RESPONSE,
    PATIENT_RESPONSE,
    RESCHEDULE_REQUEST,
    RESCHEDULE_RESPONSE,
    STALE_VERSION_RESPONSE,
)
from .models import Doctor, Patient
from .queries import available_slots, upcoming_appointments
from .scheduling import SLOT_DURATION
from .serializers import (
    ApiErrorResponseSerializer,
    AppointmentSerializer,
    AvailabilityQuerySerializer,
    AvailabilitySerializer,
    BookingRequestSerializer,
    CancellationRequestSerializer,
    DiscoveryQuerySerializer,
    DiscoverySerializer,
    RescheduleRequestSerializer,
    UpcomingQuerySerializer,
)

BOOKING_ERROR_STATUS = {
    "DOCTOR_NOT_FOUND": status.HTTP_404_NOT_FOUND,
    "PATIENT_NOT_FOUND": status.HTTP_404_NOT_FOUND,
    "APPOINTMENT_NOT_FOUND": status.HTTP_404_NOT_FOUND,
    "SLOT_ALREADY_BOOKED": status.HTTP_409_CONFLICT,
    "PATIENT_ALREADY_BOOKED": status.HTTP_409_CONFLICT,
    "APPOINTMENT_CANCELLED": status.HTTP_409_CONFLICT,
    "STALE_VERSION": status.HTTP_409_CONFLICT,
}
APPOINTMENT_ID = OpenApiParameter(
    "appointment_id", OpenApiTypes.UUID, OpenApiParameter.PATH, required=True
)
ERROR_RESPONSES = dict.fromkeys((400, 401, 404, 429), ApiErrorResponseSerializer)
MUTATION_ERRORS = {**ERROR_RESPONSES, 409: ApiErrorResponseSerializer}
RESPONSE_HEADERS = [
    OpenApiParameter(
        "X-Request-ID",
        OpenApiTypes.UUID,
        OpenApiParameter.HEADER,
        response=True,
        description="Server-generated ID to include when reporting a request.",
    ),
    OpenApiParameter(
        "Retry-After",
        OpenApiTypes.INT,
        OpenApiParameter.HEADER,
        response=[429],
        description="Seconds to wait before retrying.",
    ),
]


class ClinicAPIView(APIView):
    authentication_classes = (TokenAuthentication,)
    throttle_classes = (ScopedRateThrottle,)

    @property
    def throttle_scope(self):
        return "read" if self.request.method in SAFE_METHODS else "write"

    def get_permissions(self):
        return [IsAuthenticated() if settings.CLINIC_REQUIRE_AUTHENTICATION else AllowAny()]


def _validate_id(field, value):
    try:
        return serializers.UUIDField().run_validation(value)
    except ValidationError as error:
        raise ValidationError({field: error.detail}) from error


class AppointmentCreateView(ClinicAPIView):
    @extend_schema(
        summary="Book a 30-minute appointment",
        request=BookingRequestSerializer,
        parameters=RESPONSE_HEADERS,
        responses={201: AppointmentSerializer, **MUTATION_ERRORS},
        examples=[BOOK_REQUEST, BOOK_RESPONSE],
    )
    def post(self, request):
        booking = BookingRequestSerializer(data=request.data)
        booking.is_valid(raise_exception=True)
        appointment = book_appointment(**booking.validated_data)
        return Response(AppointmentSerializer(appointment).data, status=status.HTTP_201_CREATED)


class DoctorAvailabilityView(ClinicAPIView):
    @extend_schema(
        summary="List free slots on a Nairobi calendar date",
        parameters=[
            *RESPONSE_HEADERS,
            OpenApiParameter("doctor_id", OpenApiTypes.UUID, OpenApiParameter.PATH, required=True),
            AvailabilityQuerySerializer,
        ],
        responses={200: AvailabilitySerializer, **ERROR_RESPONSES},
        examples=[AVAILABILITY_RESPONSE, INVALID_DATE_RESPONSE],
    )
    def get(self, request, doctor_id):
        doctor_id = _validate_id("doctor_id", doctor_id)
        query = AvailabilityQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        day = query.validated_data["date"]
        slots = [
            {"starts_at": starts_at, "ends_at": starts_at + SLOT_DURATION}
            for starts_at in available_slots(doctor_id, day)
        ]
        return Response(
            AvailabilitySerializer({"doctor_id": doctor_id, "date": day, "slots": slots}).data
        )


class AppointmentCancelView(ClinicAPIView):
    @extend_schema(
        summary="Cancel a future appointment and release its slot",
        parameters=[APPOINTMENT_ID, *RESPONSE_HEADERS],
        request=CancellationRequestSerializer,
        responses={200: AppointmentSerializer, **MUTATION_ERRORS},
        examples=[CANCEL_REQUEST, CANCEL_RESPONSE, STALE_VERSION_RESPONSE],
    )
    def patch(self, request, appointment_id):
        appointment_id = _validate_id("appointment_id", appointment_id)
        cancellation = CancellationRequestSerializer(data=request.data)
        cancellation.is_valid(raise_exception=True)
        appointment = cancel_appointment(
            appointment_id=appointment_id, **cancellation.validated_data
        )
        return Response(AppointmentSerializer(appointment).data)


class AppointmentRescheduleView(ClinicAPIView):
    @extend_schema(
        summary="Move an appointment to another slot with the same doctor",
        parameters=[APPOINTMENT_ID, *RESPONSE_HEADERS],
        request=RescheduleRequestSerializer,
        responses={200: AppointmentSerializer, **MUTATION_ERRORS},
        examples=[RESCHEDULE_REQUEST, RESCHEDULE_RESPONSE, STALE_VERSION_RESPONSE],
    )
    def patch(self, request, appointment_id):
        appointment_id = _validate_id("appointment_id", appointment_id)
        reschedule = RescheduleRequestSerializer(data=request.data)
        reschedule.is_valid(raise_exception=True)
        appointment = reschedule_appointment(
            appointment_id=appointment_id, **reschedule.validated_data
        )
        return Response(AppointmentSerializer(appointment).data)


class PatientAppointmentsView(ClinicAPIView):
    @extend_schema(
        summary="List the patient's upcoming appointments",
        parameters=[
            OpenApiParameter("patient_id", OpenApiTypes.UUID, OpenApiParameter.PATH, required=True),
            UpcomingQuerySerializer,
            *RESPONSE_HEADERS,
        ],
        responses={200: AppointmentSerializer(many=True), **ERROR_RESPONSES},
        examples=[BOOK_RESPONSE],
    )
    def get(self, request, patient_id):
        patient_id = _validate_id("patient_id", patient_id)
        query = UpcomingQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        appointments = upcoming_appointments(patient_id, **query.validated_data)
        return Response(AppointmentSerializer(appointments, many=True).data)


def _discovery(model, query_params):
    query = DiscoveryQuerySerializer(data=query_params)
    query.is_valid(raise_exception=True)
    options = query.validated_data
    rows = model.objects.all()
    if "id" in options:
        rows = rows.filter(pk=options["id"])
    if "search" in options:
        rows = rows.filter(name__icontains=options["search"])
    rows = rows.order_by(options["ordering"], "id").values("id", "name")
    return Response(DiscoverySerializer(rows, many=True).data)


class DoctorListView(ClinicAPIView):
    @extend_schema(
        summary="List the demo doctors",
        parameters=[DiscoveryQuerySerializer, *RESPONSE_HEADERS],
        responses={200: DiscoverySerializer(many=True), **ERROR_RESPONSES},
        examples=[DOCTOR_RESPONSE],
    )
    def get(self, request):
        return _discovery(Doctor, request.query_params)


class PatientListView(ClinicAPIView):
    @extend_schema(
        summary="List the synthetic demo patients",
        parameters=[DiscoveryQuerySerializer, *RESPONSE_HEADERS],
        responses={200: DiscoverySerializer(many=True), **ERROR_RESPONSES},
        examples=[PATIENT_RESPONSE],
    )
    def get(self, request):
        return _discovery(Patient, request.query_params)


def api_exception_handler(exc, context):
    if isinstance(exc, BookingError):
        return Response(
            {"error": {"code": exc.code, "message": str(exc), "hint": error_hint(exc.code)}},
            status=BOOKING_ERROR_STATUS.get(exc.code, status.HTTP_400_BAD_REQUEST),
        )
    response = exception_handler(exc, context)
    if response is None:
        return None
    if isinstance(exc, ValidationError):
        error = {
            "code": "INVALID_INPUT",
            "message": "Check the request details and try again.",
            "details": response.data,
        }
    else:
        code = exc.get_codes() if hasattr(exc, "get_codes") else None
        detail = response.data.get("detail", "The request could not be processed.")
        error = {
            "code": code.upper() if isinstance(code, str) else "REQUEST_ERROR",
            "message": detail,
        }
    error["hint"] = error_hint(error["code"])
    response.data = {"error": error}
    return response


def error_hint(code):
    return ERROR_HINTS.get(code, "Check the OpenAPI schema for this request and retry.")


def server_error(request):
    return JsonResponse(
        {
            "error": {
                "code": "SERVER_ERROR",
                "message": "An unexpected server error occurred.",
                "hint": "Report the X-Request-ID response header to the API operator.",
            }
        },
        status=500,
    )
