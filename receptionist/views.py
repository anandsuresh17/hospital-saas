
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth.models import User
from django.utils import timezone
from django.utils.crypto import get_random_string
from django.db import transaction, IntegrityError
from django.db.models import Q
from django.views.decorators.http import require_POST

from platform_admin.models import (
    Hospital,
    Patient,
    HospitalPatient,
    Appointment,
)

from .forms import (
    PatientRegistrationForm,
    PatientUpdateForm,
    AppointmentForm,
)


# --------------------------------------------------
# TEMPORARY HOSPITAL SELECTION
# --------------------------------------------------

def get_test_hospital():

    return Hospital.objects.get(
        email="citycare@example.com"
    )


# --------------------------------------------------
# GENERATE INTERNAL USERNAME
# --------------------------------------------------

def generate_internal_username():

    while True:

        username = f"patient_{get_random_string(12)}"

        if not User.objects.filter(username=username).exists():
            return username


# --------------------------------------------------
# RECEPTIONIST DASHBOARD
# --------------------------------------------------

def receptionist_dashboard(request):

    hospital = get_test_hospital()
    today = timezone.localdate()

    total_patients = HospitalPatient.objects.filter(
        hospital=hospital
    ).count()

    today_appointments = Appointment.objects.filter(
        hospital=hospital,
        date=today
    ).count()

    pending_appointments = Appointment.objects.filter(
        hospital=hospital,
        status="Pending"
    ).count()

    upcoming_appointments = Appointment.objects.filter(
        hospital=hospital,
        date__gte=today,
        status="Confirmed"
    ).count()

    appointments = Appointment.objects.filter(
        hospital=hospital,
        date=today
    ).select_related(
        "patient__patient__user",
        "doctor__user",
        "department"
    ).order_by("time")

    context = {
        "hospital": hospital,
        "total_patients": total_patients,
        "today_appointments": today_appointments,
        "pending_appointments": pending_appointments,
        "upcoming_appointments": upcoming_appointments,
        "appointments": appointments,
    }

    return render(
        request,
        "reception_dashboard.html",
        context
    )


# --------------------------------------------------
# PATIENT LIST AND SEARCH
# --------------------------------------------------

def receptionist_patients(request):

    hospital = get_test_hospital()

    search_query = request.GET.get("q", "").strip()

    patients = HospitalPatient.objects.filter(
        hospital=hospital
    ).select_related(
        "patient__user"
    ).order_by("-registered_at")

    if search_query:

        patients = patients.filter(
            Q(patient__user__first_name__icontains=search_query) |
            Q(patient__user__last_name__icontains=search_query) |
            Q(patient__user__username__icontains=search_query) |
            Q(patient__user__email__icontains=search_query) |
            Q(patient__contact_number__icontains=search_query) |
            Q(patient_id_code__icontains=search_query)
        )

    context = {
        "hospital": hospital,
        "patients": patients,
        "search_query": search_query,
    }

    return render(
        request,
        "reception_patients.html",
        context
    )


# --------------------------------------------------
# GENERATE HOSPITAL-SPECIFIC PATIENT ID
# --------------------------------------------------

def generate_patient_id(hospital):

    prefix = f"H{hospital.id}-P"

    existing_codes = HospitalPatient.objects.filter(
        hospital=hospital,
        patient_id_code__startswith=prefix
    ).values_list(
        "patient_id_code",
        flat=True
    )

    highest_number = 0

    for code in existing_codes:

        try:
            number = int(code.replace(prefix, "", 1))
            highest_number = max(highest_number, number)

        except ValueError:
            continue

    next_number = highest_number + 1

    while HospitalPatient.objects.filter(
        hospital=hospital,
        patient_id_code=f"{prefix}{next_number}"
    ).exists():

        next_number += 1

    return f"{prefix}{next_number}"


# --------------------------------------------------
# REGISTER NEW PATIENT
# --------------------------------------------------

def receptionist_create_patient(request):

    hospital = get_test_hospital()

    if request.method == "POST":

        form = PatientRegistrationForm(request.POST)

        if form.is_valid():

            try:

                with transaction.atomic():

                    locked_hospital = Hospital.objects.select_for_update().get(
                        pk=hospital.pk
                    )

                    # Generate internal username automatically
                    username = generate_internal_username()

                    # Generate hospital-specific patient ID
                    patient_id_code = generate_patient_id(
                        locked_hospital
                    )

                    # Create Django User
                    user = User(
                        username=username,
                        first_name=form.cleaned_data["first_name"],
                        last_name=form.cleaned_data["last_name"],
                        email=form.cleaned_data["email"],
                    )

                    # Patient cannot log in until account activation
                    user.set_unusable_password()
                    user.save()

                    # Create Patient profile
                    patient = Patient.objects.create(
                        user=user,
                        date_of_birth=form.cleaned_data["date_of_birth"],
                        gender=form.cleaned_data["gender"],
                        contact_number=form.cleaned_data["contact_number"],
                        address=form.cleaned_data["address"],
                        blood_group=form.cleaned_data["blood_group"],
                        emergency_contact=form.cleaned_data["emergency_contact"],
                    )

                    # Register patient with hospital
                    registration = HospitalPatient.objects.create(
                        hospital=locked_hospital,
                        patient=patient,
                        patient_id_code=patient_id_code,
                    )

                messages.success(
                    request,
                    f"Patient registered successfully. Patient ID: {patient_id_code}"
                )

                return redirect(
                    "receptionist_patient_detail",
                    pk=registration.pk
                )

            except IntegrityError:

                messages.error(
                    request,
                    "Registration could not be completed because of a duplicate record. Please try again."
                )

    else:

        form = PatientRegistrationForm()

    return render(
        request,
        "reception_patient_form.html",
        {
            "hospital": hospital,
            "form": form,
        }
    )


# --------------------------------------------------
# PATIENT DETAILS
# --------------------------------------------------

def receptionist_patient_detail(request, pk):

    hospital = get_test_hospital()

    patient_registration = get_object_or_404(
        HospitalPatient.objects.select_related(
            "patient__user"
        ),
        pk=pk,
        hospital=hospital
    )

    return render(
        request,
        "reception_patient_detail.html",
        {
            "hospital": hospital,
            "patient_registration": patient_registration,
            "patient": patient_registration.patient,
        }
    )


# --------------------------------------------------
# EDIT PATIENT
# --------------------------------------------------

def receptionist_edit_patient(request, pk):

    hospital = get_test_hospital()

    patient_registration = get_object_or_404(
        HospitalPatient.objects.select_related(
            "patient__user"
        ),
        pk=pk,
        hospital=hospital
    )

    patient = patient_registration.patient
    user = patient.user

    initial_data = {
        "first_name": user.first_name,
        "last_name": user.last_name,
        "email": user.email,
        "date_of_birth": patient.date_of_birth,
        "gender": patient.gender,
        "contact_number": patient.contact_number,
        "address": patient.address,
        "blood_group": patient.blood_group,
        "emergency_contact": patient.emergency_contact,
    }

    if request.method == "POST":

        form = PatientUpdateForm(request.POST)

        if form.is_valid():

            data = form.cleaned_data

            user.first_name = data["first_name"]
            user.last_name = data["last_name"]
            user.email = data["email"]
            user.save()

            patient.date_of_birth = data["date_of_birth"]
            patient.gender = data["gender"]
            patient.contact_number = data["contact_number"]
            patient.address = data["address"]
            patient.blood_group = data["blood_group"]
            patient.emergency_contact = data["emergency_contact"]

            patient.save()

            messages.success(
                request,
                "Patient details updated successfully."
            )

            return redirect(
                "receptionist_patient_detail",
                pk=patient_registration.pk
            )

    else:

        form = PatientUpdateForm(
            initial=initial_data
        )

    return render(
        request,
        "reception_patient_form.html",
        {
            "hospital": hospital,
            "form": form,
            "edit_mode": True,
            "patient_registration": patient_registration,
        }
    )


# --------------------------------------------------
# APPOINTMENT LIST AND SEARCH
# --------------------------------------------------

def receptionist_appointments(request):

    hospital = get_test_hospital()

    search_query = request.GET.get("q", "").strip()

    appointments = Appointment.objects.filter(
        hospital=hospital
    ).select_related(
        "patient__patient__user",
        "doctor__user",
        "department"
    ).order_by(
        "-date",
        "-time"
    )

    if search_query:

        appointments = appointments.filter(
            Q(patient__patient__user__first_name__icontains=search_query) |
            Q(patient__patient__user__last_name__icontains=search_query) |
            Q(patient__patient__user__username__icontains=search_query) |
            Q(patient__patient_id_code__icontains=search_query) |
            Q(doctor__user__first_name__icontains=search_query) |
            Q(doctor__user__last_name__icontains=search_query)
        )

    context = {
        "hospital": hospital,
        "appointments": appointments,
        "search_query": search_query,
    }

    return render(
        request,
        "reception_appointments.html",
        context
    )


# --------------------------------------------------
# CREATE APPOINTMENT
# --------------------------------------------------

def receptionist_create_appointment(request):

    hospital = get_test_hospital()

    if request.method == "POST":

        form = AppointmentForm(
            request.POST,
            hospital=hospital
        )

        if form.is_valid():

            appointment = form.save(commit=False)
            appointment.hospital = hospital
            appointment.save()

            messages.success(
                request,
                "Appointment created successfully."
            )

            return redirect(
                "receptionist_appointments"
            )

    else:

        form = AppointmentForm(
            hospital=hospital
        )

    return render(
        request,
        "reception_appointment_form.html",
        {
            "hospital": hospital,
            "form": form,
        }
    )


# --------------------------------------------------
# APPOINTMENT DETAILS
# --------------------------------------------------

def receptionist_appointment_detail(request, pk):

    hospital = get_test_hospital()

    appointment = get_object_or_404(
        Appointment.objects.select_related(
            "patient__patient__user",
            "doctor__user",
            "department"
        ),
        pk=pk,
        hospital=hospital
    )

    return render(
        request,
        "reception_appointment_detail.html",
        {
            "hospital": hospital,
            "appointment": appointment,
        }
    )


# --------------------------------------------------
# EDIT APPOINTMENT
# --------------------------------------------------

def receptionist_edit_appointment(request, pk):

    hospital = get_test_hospital()

    appointment = get_object_or_404(
        Appointment,
        pk=pk,
        hospital=hospital
    )

    if request.method == "POST":

        form = AppointmentForm(
            request.POST,
            instance=appointment,
            hospital=hospital
        )

        if form.is_valid():

            form.save()

            messages.success(
                request,
                "Appointment updated successfully."
            )

            return redirect(
                "receptionist_appointment_detail",
                pk=appointment.pk
            )

    else:

        form = AppointmentForm(
            instance=appointment,
            hospital=hospital
        )

    return render(
        request,
        "reception_appointment_form.html",
        {
            "hospital": hospital,
            "form": form,
            "edit_mode": True,
            "appointment": appointment,
        }
    )


# --------------------------------------------------
# CANCEL APPOINTMENT
# --------------------------------------------------

@require_POST
def receptionist_cancel_appointment(request, pk):

    hospital = get_test_hospital()

    appointment = get_object_or_404(
        Appointment,
        pk=pk,
        hospital=hospital
    )

    if appointment.status != "Completed":

        appointment.status = "Cancelled"

        appointment.save(
            update_fields=["status"]
        )

        messages.success(
            request,
            "Appointment cancelled successfully."
        )

    else:

        messages.warning(
            request,
            "A completed appointment cannot be cancelled."
        )

    return redirect(
        "receptionist_appointment_detail",
        pk=appointment.pk
    )
