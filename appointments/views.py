from django.http import JsonResponse
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView, exception_handler

from .booking import book_appointment
from .errors import BookingError
from .serializers import AppointmentSerializer, BookingRequestSerializer

BOOKING_ERROR_STATUS = {
    "DOCTOR_NOT_FOUND": status.HTTP_404_NOT_FOUND,
    "PATIENT_NOT_FOUND": status.HTTP_404_NOT_FOUND,
    "SLOT_ALREADY_BOOKED": status.HTTP_409_CONFLICT,
    "PATIENT_ALREADY_BOOKED": status.HTTP_409_CONFLICT,
}


class AppointmentCreateView(APIView):
    def post(self, request):
        booking = BookingRequestSerializer(data=request.data)
        booking.is_valid(raise_exception=True)
        try:
            appointment = book_appointment(**booking.validated_data)
        except BookingError as error:
            return Response(
                {"error": {"code": error.code, "message": str(error)}},
                status=BOOKING_ERROR_STATUS.get(error.code, status.HTTP_400_BAD_REQUEST),
            )
        return Response(AppointmentSerializer(appointment).data, status=status.HTTP_201_CREATED)


def api_exception_handler(exc, context):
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
