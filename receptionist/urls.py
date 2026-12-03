from django.urls import path
from . import views

app_name = "receptionist"

urlpatterns = [
    # Dashboard
    path(
        "",
        views.receptionist_dashboard,
        name="receptionist_dashboard",
    ),

    # Patients
    path(
        "patients/",
        views.receptionist_patients,
        name="receptionist_patients",
    ),
    path(
        "patients/create/",
        views.receptionist_create_patient,
        name="receptionist_create_patient",
    ),
    path(
        "patients/<int:pk>/",
        views.receptionist_patient_detail,
        name="receptionist_patient_detail",
    ),
    path(
        "patients/<int:pk>/edit/",
        views.receptionist_edit_patient,
        name="receptionist_edit_patient",
    ),

    # Appointments
    path(
        "appointments/",
        views.receptionist_appointments,
        name="receptionist_appointments",
    ),
    path(
        "appointments/create/",
        views.receptionist_create_appointment,
        name="receptionist_create_appointment",
    ),
    path(
        "appointments/<int:pk>/",
        views.receptionist_appointment_detail,
        name="receptionist_appointment_detail",
    ),
    path(
        "appointments/<int:pk>/edit/",
        views.receptionist_edit_appointment,
        name="receptionist_edit_appointment",
    ),
    path(
        "appointments/<int:pk>/cancel/",
        views.receptionist_cancel_appointment,
        name="receptionist_cancel_appointment",
    ),
    path("billing/", views.receptionist_billing, name="receptionist_billing"),
path("billing/<int:pk>/", views.receptionist_invoice_detail, name="receptionist_invoice_detail"),
path(
    "patients/<int:pk>/deactivate/",
    views.receptionist_deactivate_patient,
    name="receptionist_deactivate_patient",
),
path(
    "billing/create/<int:pk>/",
    views.receptionist_create_invoice,
    name="receptionist_create_invoice",
),
path(
    "billing/<int:pk>/mark-paid/",
    views.receptionist_mark_invoice_paid,
    name="receptionist_mark_invoice_paid",
),
]