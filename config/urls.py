from django.urls import path

from appointments.views import AppointmentCreateView

urlpatterns = [path("appointments", AppointmentCreateView.as_view(), name="appointment-create")]
handler500 = "appointments.views.server_error"
