from django.urls import path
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

urlpatterns = [
    path("schema", SpectacularAPIView.as_view(), name="schema"),
    path("docs", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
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
handler500 = "appointments.views.server_error"
