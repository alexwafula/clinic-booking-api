from django.urls import path

from appointments.views import (
    AppointmentCancelView,
    AppointmentCreateView,
    AppointmentRescheduleView,
    DoctorAvailabilityView,
    PatientAppointmentsView,
)

urlpatterns = [
    path("appointments", AppointmentCreateView.as_view(), name="appointment-create"),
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
