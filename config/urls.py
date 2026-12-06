from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from appointments.views import (
    AppointmentCancelView,
    AppointmentCreateView,
    AppointmentRescheduleView,
    DoctorAvailabilityView,
    DoctorListView,
    PatientAppointmentsView,
    PatientListView,
)
from config.health import LivenessView, ReadinessView

clinic_urls = [
    path("health/live", LivenessView.as_view(), name="health-live"),
    path("health/ready", ReadinessView.as_view(), name="health-ready"),
    path("appointments", AppointmentCreateView.as_view(), name="appointment-create"),
    path("doctors", DoctorListView.as_view(), name="doctor-list"),
    path("patients", PatientListView.as_view(), name="patient-list"),
    path(
        "doctors/<str:doctor_id>/availability",
        DoctorAvailabilityView.as_view(),
        name="doctor-availability",
    ),
    path(
        "appointments/<str:appointment_id>/cancel",
        AppointmentCancelView.as_view(),
        name="appointment-cancel",
    ),
    path(
        "appointments/<str:appointment_id>/reschedule",
        AppointmentRescheduleView.as_view(),
        name="appointment-reschedule",
    ),
    path(
        "patients/<str:patient_id>/appointments",
        PatientAppointmentsView.as_view(),
        name="patient-appointments",
    ),
]

schema_view = SpectacularAPIView.as_view()
swagger_view = SpectacularSwaggerView.as_view(url_name="schema")

urlpatterns = [
    path("api/v1/schema", schema_view, name="schema"),
    path("api/v1/docs", swagger_view, name="swagger-ui"),
    path("api/v1/", include((clinic_urls, "clinic"), namespace="v1")),
    path("schema", schema_view, name="legacy-schema"),
    path("docs", swagger_view, name="legacy-swagger-ui"),
    *clinic_urls,
]
handler500 = "appointments.views.server_error"
