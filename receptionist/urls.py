
from django.urls import path
from . import views

urlpatterns = [

    # Dashboard
    path(
        "",
        views.receptionist_dashboard,
        name="receptionist_dashboard"
    ),

    # Patient management
    path(
        "patients/",
        views.receptionist_patients,
        name="receptionist_patients"
    ),

    path(
        "patients/create/",
        views.receptionist_create_patient,
        name="receptionist_create_patient"
    ),

    path(
        "patients/<int:pk>/",
        views.receptionist_patient_detail,
        name="receptionist_patient_detail"
    ),

    path(
        "patients/<int:pk>/edit/",
        views.receptionist_edit_patient,
        name="receptionist_edit_patient"
    ),

    # Appointment management
    path(
        "appointments/",
        views.receptionist_appointments,
        name="receptionist_appointments"
    ),

    path(
        "appointments/create/",
        views.receptionist_create_appointment,
        name="receptionist_create_appointment"
    ),

    path(
        "appointments/<int:pk>/",
        views.receptionist_appointment_detail,
        name="receptionist_appointment_detail"
    ),

    path(
        "appointments/<int:pk>/edit/",
        views.receptionist_edit_appointment,
        name="receptionist_edit_appointment"
    ),

    path(
        "appointments/<int:pk>/cancel/",
        views.receptionist_cancel_appointment,
        name="receptionist_cancel_appointment"
    ),

]
