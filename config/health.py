from django.conf import settings
from django.db import DatabaseError, connection
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from appointments.serializers import ApiErrorResponseSerializer


class HealthSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=["ok"])
    revision = serializers.CharField()


def healthy():
    return Response({"status": "ok", "revision": settings.CLINIC_REVISION})


class LivenessView(APIView):
    @extend_schema(summary="Check the API process", responses={200: HealthSerializer})
    def get(self, request):
        return healthy()


class ReadinessView(APIView):
    @extend_schema(
        summary="Check PostgreSQL connectivity and the running revision",
        responses={200: HealthSerializer, 503: ApiErrorResponseSerializer},
    )
    def get(self, request):
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
        except DatabaseError:
            return Response(
                {
                    "error": {
                        "code": "DATABASE_UNAVAILABLE",
                        "message": "The database is unavailable.",
                        "hint": "Retry shortly. If it persists, report the X-Request-ID.",
                    }
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return healthy()
