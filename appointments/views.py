from django.http import JsonResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView, exception_handler

from .booking import book_appointment, cancel_appointment, reschedule_appointment
from .errors import BookingError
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
    DiscoverySerializer,
    RescheduleRequestSerializer,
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
ERROR_RESPONSES = dict.fromkeys((400, 404, 409), ApiErrorResponseSerializer)


def _validate_id(field, value):
    try:
        return serializers.UUIDField().run_validation(value)
    except ValidationError as error:
        raise ValidationError({field: error.detail}) from error


class AppointmentCreateView(APIView):
    @extend_schema(
        summary="Book a 30-minute appointment",
        request=BookingRequestSerializer,
        responses={201: AppointmentSerializer, **ERROR_RESPONSES},
    )
    def post(self, request):
        booking = BookingRequestSerializer(data=request.data)
        booking.is_valid(raise_exception=True)
        appointment = book_appointment(**booking.validated_data)
        return Response(AppointmentSerializer(appointment).data, status=status.HTTP_201_CREATED)


class DoctorAvailabilityView(APIView):
    @extend_schema(
        summary="List free slots on a Nairobi calendar date",
        parameters=[
            OpenApiParameter("doctor_id", OpenApiTypes.UUID, OpenApiParameter.PATH, required=True),
            AvailabilityQuerySerializer,
        ],
        responses={
            200: AvailabilitySerializer,
            400: ApiErrorResponseSerializer,
            404: ApiErrorResponseSerializer,
        },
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


class AppointmentCancelView(APIView):
    @extend_schema(
        summary="Cancel a future appointment and release its slot",
        parameters=[APPOINTMENT_ID],
        request=CancellationRequestSerializer,
        responses={200: AppointmentSerializer, **ERROR_RESPONSES},
    )
    def patch(self, request, appointment_id):
        appointment_id = _validate_id("appointment_id", appointment_id)
        cancellation = CancellationRequestSerializer(data=request.data)
        cancellation.is_valid(raise_exception=True)
        appointment = cancel_appointment(
            appointment_id=appointment_id, **cancellation.validated_data
        )
        return Response(AppointmentSerializer(appointment).data)


class AppointmentRescheduleView(APIView):
    @extend_schema(
        summary="Move an appointment to another slot with the same doctor",
        parameters=[APPOINTMENT_ID],
        request=RescheduleRequestSerializer,
        responses={200: AppointmentSerializer, **ERROR_RESPONSES},
    )
    def patch(self, request, appointment_id):
        appointment_id = _validate_id("appointment_id", appointment_id)
        reschedule = RescheduleRequestSerializer(data=request.data)
        reschedule.is_valid(raise_exception=True)
        appointment = reschedule_appointment(
            appointment_id=appointment_id, **reschedule.validated_data
        )
        return Response(AppointmentSerializer(appointment).data)


class PatientAppointmentsView(APIView):
    @extend_schema(
        summary="List the patient's upcoming appointments",
        parameters=[
            OpenApiParameter("patient_id", OpenApiTypes.UUID, OpenApiParameter.PATH, required=True)
        ],
        responses={
            200: AppointmentSerializer(many=True),
            400: ApiErrorResponseSerializer,
            404: ApiErrorResponseSerializer,
        },
    )
    def get(self, request, patient_id):
        patient_id = _validate_id("patient_id", patient_id)
        return Response(AppointmentSerializer(upcoming_appointments(patient_id), many=True).data)


class DoctorListView(APIView):
    @extend_schema(summary="List the demo doctors", responses={200: DiscoverySerializer(many=True)})
    def get(self, request):
        doctors = Doctor.objects.order_by("name", "id").values("id", "name")
        return Response(DiscoverySerializer(doctors, many=True).data)


class PatientListView(APIView):
    @extend_schema(
        summary="List the synthetic demo patients",
        responses={200: DiscoverySerializer(many=True)},
    )
    def get(self, request):
        patients = Patient.objects.order_by("name", "id").values("id", "name")
        return Response(DiscoverySerializer(patients, many=True).data)


def api_exception_handler(exc, context):
    if isinstance(exc, BookingError):
        return Response(
            {"error": {"code": exc.code, "message": str(exc)}},
            status=BOOKING_ERROR_STATUS.get(exc.code, status.HTTP_400_BAD_REQUEST),
        )
    response = exception_handler(exc, context)
    if response is None:
        return None
    if isinstance(exc, ValidationError):
        error = {
            "code": "INVALID_INPUT",
            "message": "Check the appointment details and try again.",
            "details": response.data,
        }
    else:
        code = exc.get_codes() if hasattr(exc, "get_codes") else None
        detail = response.data.get("detail", "The request could not be processed.")
        error = {
            "code": code.upper() if isinstance(code, str) else "REQUEST_ERROR",
            "message": detail,
        }
    response.data = {"error": error}
    return response


def server_error(request):
    return JsonResponse(
        {"error": {"code": "SERVER_ERROR", "message": "An unexpected server error occurred."}},
        status=500,
    )
