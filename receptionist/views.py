
from datetime import datetime, timedelta

from django.shortcuts import render, redirect, get_object_or_404
from django.http import Http404
from django.contrib import messages
from django.contrib.auth.models import User
from django.utils import timezone
from django.utils.crypto import get_random_string
from django.db import transaction, IntegrityError
from django.db.models import Q, Sum, Exists, OuterRef
from django.views.decorators.http import require_POST
from django.utils.dateparse import parse_date
from decimal import Decimal

from platform_admin.models import (
    Hospital,
    Patient,
    HospitalPatient,
    Appointment,
    Doctor,
    DoctorAvailability,
    Invoice,
)

from .forms import (
    PatientRegistrationForm,
    PatientUpdateForm,
    AppointmentForm,
    InvoiceCreateForm
)


# ==================================================
# TEMPORARY HOSPITAL SELECTION
# The homepage stores the selected hospital ID in the session.
# Replace this with authenticated receptionist-role lookup later.
# ==================================================

def get_selected_hospital(request):
    hospital_id = request.session.get('selected_hospital_id')

    if not hospital_id:
        raise Http404(
            "Please select a hospital from the homepage first."
        )

    return get_object_or_404(
        Hospital,
        pk=hospital_id,
        is_active=True
    )


# ==================================================
# APPOINTMENT SLOT HELPERS
# ==================================================

def get_available_slots(
    hospital,
    doctor,
    selected_date,
    exclude_appointment_id=None
):
    if selected_date < timezone.localdate():
        return []

    availability = DoctorAvailability.objects.filter(
        doctor=doctor,
        day=selected_date.weekday(),
        is_available=True
    ).first()

    if not availability:
        return []

    duration = availability.appointment_duration

    if duration <= 0:
        return []

    booked_appointments = Appointment.objects.filter(
        hospital=hospital,
        doctor=doctor,
        date=selected_date
    ).exclude(status="Cancelled")

    if exclude_appointment_id:
        booked_appointments = booked_appointments.exclude(
            pk=exclude_appointment_id
        )

    booked_times = set(
        booked_appointments.values_list("time", flat=True)
    )

    current_time = timezone.localtime().time()

    slots = []

    slot_datetime = datetime.combine(
        selected_date,
        availability.start_time
    )

    end_datetime = datetime.combine(
        selected_date,
        availability.end_time
    )

    while (
        slot_datetime + timedelta(minutes=duration)
        <= end_datetime
    ):
        slot_start = slot_datetime.time()

        slot_end = (
            slot_datetime + timedelta(minutes=duration)
        ).time()

        overlaps_break = False

        if availability.break_start and availability.break_end:
            if (
                slot_start < availability.break_end
                and slot_end > availability.break_start
            ):
                overlaps_break = True

        is_past_slot = (
            selected_date == timezone.localdate()
            and slot_start <= current_time
        )

        is_booked = slot_start in booked_times

        if not overlaps_break and not is_past_slot and not is_booked:
            slots.append({
                "value": slot_start.strftime("%H:%M"),
                "label": slot_start.strftime("%I:%M %p"),
            })

        slot_datetime += timedelta(minutes=duration)

    return slots


def is_slot_available(
    hospital,
    doctor,
    selected_date,
    selected_time,
    exclude_appointment_id=None
):
    available_slots = get_available_slots(
        hospital,
        doctor,
        selected_date,
        exclude_appointment_id
    )

    return any(
        slot["value"] == selected_time.strftime("%H:%M")
        for slot in available_slots
    )


# ==================================================
# PATIENT ID AND USERNAME HELPERS
# ==================================================

def generate_internal_username():
    while True:
        username = f"patient_{get_random_string(12)}"

        if not User.objects.filter(username=username).exists():
            return username


def generate_patient_id(hospital):
    prefix = f"H{hospital.id}-P"

    existing_codes = HospitalPatient.objects.filter(
        hospital=hospital,
        patient_id_code__startswith=prefix
    ).values_list("patient_id_code", flat=True)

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


# ==================================================
# DASHBOARD
# ==================================================

def receptionist_dashboard(request):
    hospital = get_selected_hospital(request)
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
        "rec_dashboard.html",
        context
    )


# ==================================================
# PATIENT LIST AND SEARCH
# ==================================================

def receptionist_patients(request):
    hospital = get_selected_hospital(request)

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
        "rec_patients.html",
        context
    )


# ==================================================
# CREATE PATIENT
# ==================================================

def receptionist_create_patient(request):
    hospital = get_selected_hospital(request)

    if request.method == "POST":
        form = PatientRegistrationForm(request.POST)

        if form.is_valid():
            try:
                with transaction.atomic():

                    locked_hospital = Hospital.objects.select_for_update().get(
                        pk=hospital.pk
                    )

                    username = generate_internal_username()

                    patient_id_code = generate_patient_id(
                        locked_hospital
                    )

                    user = User(
                        username=username,
                        first_name=form.cleaned_data["first_name"],
                        last_name=form.cleaned_data["last_name"],
                        email=form.cleaned_data["email"],
                    )

                    user.set_unusable_password()
                    user.save()

                    patient = Patient.objects.create(
                        user=user,
                        date_of_birth=form.cleaned_data["date_of_birth"],
                        gender=form.cleaned_data["gender"],
                        contact_number=form.cleaned_data["contact_number"],
                        address=form.cleaned_data["address"],
                        blood_group=form.cleaned_data["blood_group"],
                        emergency_contact=form.cleaned_data["emergency_contact"],
                    )

                    registration = HospitalPatient.objects.create(
                        hospital=locked_hospital,
                        patient=patient,
                        patient_id_code=patient_id_code,
                    )

                messages.success(
                    request,
                    f"Patient registered successfully. Patient ID: {patient_id_code}"
                )

                return redirect("receptionist:receptionist_patients")
            except IntegrityError:
                messages.error(
                    request,
                    "Registration failed because of a duplicate record. Please try again."
                )

    else:
        form = PatientRegistrationForm()

    return render(
        request,
        "rec_patient_form.html",
        {
            "hospital": hospital,
            "form": form,
            "edit_mode": False,
        }
    )


# ==================================================
# PATIENT DETAIL
# Uses the existing patient-list template
# ==================================================

def receptionist_patient_detail(request, pk):
    hospital = get_selected_hospital(request)

    patient_registration = get_object_or_404(
        HospitalPatient.objects.select_related("patient__user"),
        pk=pk,
        hospital=hospital
    )

    return render(
        request,
        "rec_patients.html",
        {
            "hospital": hospital,
            "patients": [patient_registration],
            "patient_registration": patient_registration,
            "patient": patient_registration.patient,
            "detail_mode": True,
        }
    )


# ==================================================
# EDIT PATIENT
# ==================================================

def receptionist_edit_patient(request, pk):
    hospital = get_selected_hospital(request)

    patient_registration = get_object_or_404(
        HospitalPatient.objects.select_related("patient__user"),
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

            return redirect("receptionist:receptionist_patients")

    else:
        form = PatientUpdateForm(initial=initial_data)

    return render(
        request,
        "rec_patient_form.html",
        {
            "hospital": hospital,
            "form": form,
            "edit_mode": True,
            "patient_registration": patient_registration,
        }
    )

# ==================================================
# APPOINTMENT LIST AND SEARCH
# ==================================================

# ==================================================
# APPOINTMENT LIST AND SEARCH
# ==================================================

def receptionist_appointments(request):

    hospital = get_selected_hospital(request)

    search_query = request.GET.get("q", "").strip()

    appointments = Appointment.objects.filter(
        hospital=hospital
    ).select_related(
        "patient__patient__user",
        "doctor__user",
        "department"
    ).annotate(
        has_invoice=Exists(
            Invoice.objects.filter(
                appointment_id=OuterRef("pk")
            )
        )
    ).order_by("-date", "-time")

    # Search appointments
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
        "rec_appointments.html",
        context
    )


# ==================================================
# CREATE APPOINTMENT
# TWO-STEP POST WORKFLOW
# ==================================================

# ==================================================
# CREATE APPOINTMENT
# CHECK EXISTING APPOINTMENTS + AVAILABLE SLOTS
# ==================================================



def receptionist_create_appointment(request):

    hospital = get_selected_hospital(request)

    available_slots = []
    doctor_availability = []
    slots_checked = False
    selected_doctor = None
    selected_date = None

    # ==========================================
    # POST REQUEST
    # ==========================================

    if request.method == "POST":

        action = request.POST.get("action")

        doctor_id = request.POST.get("doctor")
        date_string = request.POST.get("date")

        selected_date = (
            parse_date(date_string)
            if date_string else None
        )

        # Get doctor belonging to this hospital
        if doctor_id:

            selected_doctor = Doctor.objects.filter(
                pk=doctor_id,
                hospital=hospital
            ).first()

        # ==========================================
        # RETRIEVE DOCTOR WEEKLY AVAILABILITY
        # ==========================================

        if selected_doctor:

            doctor_availability = DoctorAvailability.objects.filter(
                doctor=selected_doctor,
                is_available=True
            ).order_by("day")

        # ==========================================
        # RETRIEVE AVAILABLE TIME SLOTS
        # ==========================================

        if selected_doctor and selected_date:

            available_slots = get_available_slots(
                hospital,
                selected_doctor,
                selected_date
            )

        # ==========================================
        # STEP 1: CHECK AVAILABLE TIMES
        # ==========================================

        if action == "check_slots":

            slots_checked = True

            form = AppointmentForm(
                hospital=hospital,
                available_slots=available_slots,
                initial={
                    "patient": request.POST.get("patient"),
                    "department": request.POST.get("department"),
                    "doctor": doctor_id,
                    "date": selected_date,
                    "reason": request.POST.get("reason", ""),
                    "status": request.POST.get("status") or "Pending",
                }
            )

            return render(
                request,
                "rec_appointment_form.html",
                {
                    "hospital": hospital,
                    "form": form,
                    "available_slots": available_slots,
                    "doctor_availability": doctor_availability,
                    "slots_checked": slots_checked,
                    "edit_mode": False,
                    "selected_doctor": selected_doctor,
                    "selected_date": selected_date,
                }
            )

        # ==========================================
        # STEP 2: SCHEDULE APPOINTMENT
        # ==========================================

        form = AppointmentForm(
            request.POST,
            hospital=hospital,
            available_slots=available_slots
        )

        slots_checked = True

        if form.is_valid():

            doctor = form.cleaned_data["doctor"]
            selected_date = form.cleaned_data["date"]

            selected_time_string = form.cleaned_data["time"]

            selected_time = datetime.strptime(
                selected_time_string,
                "%H:%M"
            ).time()

            # Check availability again before saving
            if not is_slot_available(
                hospital,
                doctor,
                selected_date,
                selected_time
            ):

                form.add_error(
                    "time",
                    "This time slot is no longer available. "
                    "Please check available times again."
                )

            else:

                appointment = form.save(commit=False)

                appointment.hospital = hospital
                appointment.time = selected_time

                appointment.save()

                messages.success(
                    request,
                    "Appointment scheduled successfully."
                )

                return redirect(
                    "receptionist:receptionist_appointments"
                )

        # Retrieve availability again for the selected doctor
        doctor = form.cleaned_data.get("doctor") if form.is_bound else selected_doctor

        if doctor:
            doctor_availability = DoctorAvailability.objects.filter(
                doctor=doctor,
                is_available=True
            ).order_by("day")

        return render(
            request,
            "rec_appointment_form.html",
            {
                "hospital": hospital,
                "form": form,
                "available_slots": available_slots,
                "doctor_availability": doctor_availability,
                "slots_checked": slots_checked,
                "edit_mode": False,
                "selected_doctor": doctor,
                "selected_date": selected_date,
            }
        )

    # ==========================================
    # GET REQUEST
    # ==========================================

    form = AppointmentForm(
        hospital=hospital
    )

    return render(
        request,
        "rec_appointment_form.html",
        {
            "hospital": hospital,
            "form": form,
            "available_slots": available_slots,
            "doctor_availability": [],
            "slots_checked": slots_checked,
            "edit_mode": False,
            "selected_doctor": None,
            "selected_date": None,
        }
    )

# APPOINTMENT DETAIL
# Uses the existing appointment-list template
# ==================================================

def receptionist_appointment_detail(request, pk):
    hospital = get_selected_hospital(request)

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
        "rec_appointments.html",
        {
            "hospital": hospital,
            "appointments": [appointment],
            "appointment": appointment,
            "detail_mode": True,
        }
    )


# ==================================================
# EDIT APPOINTMENT
# ==================================================

def receptionist_edit_appointment(request, pk):
    hospital = get_selected_hospital(request)

    appointment = get_object_or_404(
        Appointment.objects.select_related(
            "patient__patient__user",
            "doctor__user",
            "department"
        ),
        pk=pk,
        hospital=hospital
    )

    available_slots = []
    slots_checked = False

    if request.method == "POST":

        doctor_id = request.POST.get("doctor")
        date_string = request.POST.get("date")

        selected_date = (
            parse_date(date_string)
            if date_string else None
        )

        doctor = None

        if doctor_id:
            doctor = Doctor.objects.filter(
                pk=doctor_id,
                hospital=hospital
            ).first()

        if doctor and selected_date:
            available_slots = get_available_slots(
                hospital,
                doctor,
                selected_date,
                exclude_appointment_id=appointment.pk
            )

            # Retain the existing time if it is still selected
            selected_time_string = request.POST.get("time")

            if (
                selected_date == appointment.date
                and doctor.pk == appointment.doctor_id
                and selected_time_string == appointment.time.strftime("%H:%M")
            ):
                available_slots.append({
                    "value": appointment.time.strftime("%H:%M"),
                    "label": appointment.time.strftime("%I:%M %p") + " (Current)",
                })

        form = AppointmentForm(
            request.POST,
            instance=appointment,
            hospital=hospital,
            available_slots=available_slots
        )

        if request.POST.get("action") == "check_slots":
            slots_checked = True

            return render(
                request,
                "rec_appointment_form.html",
                {
                    "hospital": hospital,
                    "form": form,
                    "available_slots": available_slots,
                    "slots_checked": slots_checked,
                    "edit_mode": True,
                    "appointment": appointment,
                }
            )

        slots_checked = True

        if form.is_valid():
            doctor = form.cleaned_data["doctor"]
            selected_date = form.cleaned_data["date"]
            selected_time_string = form.cleaned_data["time"]

            selected_time = datetime.strptime(
                selected_time_string,
                "%H:%M"
            ).time()

            if not is_slot_available(
                hospital,
                doctor,
                selected_date,
                selected_time,
                exclude_appointment_id=appointment.pk
            ) and not (
                doctor.pk == appointment.doctor_id
                and selected_date == appointment.date
                and selected_time == appointment.time
            ):
                form.add_error(
                    "time",
                    "This appointment time is no longer available."
                )

            else:
                updated_appointment = form.save(commit=False)
                updated_appointment.hospital = hospital
                updated_appointment.time = selected_time
                updated_appointment.save()

                messages.success(
                    request,
                    "Appointment updated successfully."
                )

                return redirect(
                    "receptionist:receptionist_appointments"
                )

    else:
        available_slots = get_available_slots(
            hospital,
            appointment.doctor,
            appointment.date,
            exclude_appointment_id=appointment.pk
        )

        current_time_value = appointment.time.strftime("%H:%M")

        if not any(
            slot["value"] == current_time_value
            for slot in available_slots
        ):
            available_slots.append({
                "value": current_time_value,
                "label": appointment.time.strftime("%I:%M %p") + " (Current)",
            })

        form = AppointmentForm(
            instance=appointment,
            hospital=hospital,
            available_slots=available_slots
        )

    return render(
        request,
        "rec_appointment_form.html",
        {
            "hospital": hospital,
            "form": form,
            "available_slots": available_slots,
            "slots_checked": slots_checked,
            "edit_mode": True,
            "appointment": appointment,
        }
    )


# ==================================================
# CANCEL APPOINTMENT
# ==================================================

@require_POST
def receptionist_cancel_appointment(request, pk):
    hospital = get_selected_hospital(request)

    appointment = get_object_or_404(
        Appointment,
        pk=pk,
        hospital=hospital
    )

    if appointment.status != "Completed":
        appointment.status = "Cancelled"
        appointment.save(update_fields=["status"])

        messages.success(
            request,
            "Appointment cancelled successfully."
        )

    else:
        messages.warning(
            request,
            "A completed appointment cannot be cancelled."
        )

    return redirect("receptionist:receptionist_appointments")


# ==================================================
# BILLING / INVOICE LIST
# ==================================================

def receptionist_billing(request):
    hospital = get_selected_hospital(request)

    invoice_queryset = Invoice.objects.filter(
        hospital=hospital
    ).select_related(
        "patient__patient__user",
        "appointment",
        "appointment__doctor__user",
        "appointment__department"
    ).order_by("-created_at")

    # Statistics
    total_invoices = invoice_queryset.count()

    paid_invoices = invoice_queryset.filter(
        payment_status="Paid"
    ).count()

    pending_invoices = invoice_queryset.filter(
        payment_status="Pending"
    ).count()

    cancelled_invoices = invoice_queryset.filter(
        payment_status="Cancelled"
    ).count()

    total_revenue = invoice_queryset.filter(
        payment_status="Paid"
    ).aggregate(
        total=Sum("total_amount")
    )["total"] or 0

    # Search
    search_query = request.GET.get("q", "").strip()

    if search_query:
        search_filter = (
            Q(patient__patient__user__first_name__icontains=search_query) |
            Q(patient__patient__user__last_name__icontains=search_query) |
            Q(patient__patient__user__username__icontains=search_query) |
            Q(patient__patient_id_code__icontains=search_query)
        )

        if search_query.isdigit():
            search_filter |= Q(id=int(search_query))

        invoice_queryset = invoice_queryset.filter(search_filter)

    # Payment status filter
    selected_status = request.GET.get("status", "")

    valid_statuses = [
        value for value, label in Invoice.PAYMENT_STATUS_CHOICES
    ]

    if selected_status in valid_statuses:
        invoice_queryset = invoice_queryset.filter(
            payment_status=selected_status
        )
    else:
        selected_status = ""

    # Date filter
    selected_date = request.GET.get("date", "")

    if selected_date:
        parsed_date = parse_date(selected_date)

        if parsed_date:
            invoice_queryset = invoice_queryset.filter(
                created_at__date=parsed_date
            )
        else:
            selected_date = ""

    context = {
        "hospital": hospital,
        "invoices": invoice_queryset,
        "total_invoices": total_invoices,
        "paid_invoices": paid_invoices,
        "pending_invoices": pending_invoices,
        "cancelled_invoices": cancelled_invoices,
        "total_revenue": total_revenue,
        "search_query": search_query,
        "selected_status": selected_status,
        "selected_date": selected_date,
        "payment_status_choices": Invoice.PAYMENT_STATUS_CHOICES,
    }

    return render(
        request,
        "rec_billing.html",
        context
    )


# ==================================================
# INVOICE DETAIL
# ==================================================

def receptionist_invoice_detail(request, pk):
    hospital = get_selected_hospital(request)

    invoice = get_object_or_404(
        Invoice.objects.select_related(
            "hospital",
            "patient__patient__user",
            "appointment",
            "appointment__doctor__user",
            "appointment__department"
        ),
        pk=pk,
        hospital=hospital
    )

    context = {
        "hospital": hospital,
        "invoice": invoice,
    }

    return render(
        request,
        "rec_invoice_detail.html",
        context
    )

@require_POST
def receptionist_deactivate_patient(request, pk):
    hospital = get_selected_hospital(request)

    patient_registration = get_object_or_404(
        HospitalPatient,
        pk=pk,
        hospital=hospital
    )

    patient_registration.is_active = False
    patient_registration.save(update_fields=["is_active"])

    messages.success(
        request,
        "Patient deactivated successfully."
    )

    return redirect("receptionist:receptionist_patients")
# ==================================================
# CREATE INVOICE
# ==================================================

def receptionist_create_invoice(request, pk):

    hospital = get_selected_hospital(request)

    with transaction.atomic():

        appointment = get_object_or_404(
            Appointment.objects.select_for_update().select_related(
                "patient__patient__user",
                "doctor__user",
                "department",
                "hospital",
            ),
            pk=pk,
            hospital=hospital
        )

        # Only confirmed and completed appointments are eligible
        if appointment.status not in ["Confirmed", "Completed"]:
            messages.error(
                request,
                "Invoices can only be generated for confirmed or completed appointments."
            )
            return redirect(
                "receptionist:receptionist_appointments"
            )

        # Prevent duplicate invoices
        existing_invoice = Invoice.objects.filter(
            appointment=appointment
        ).first()

        if existing_invoice:
            return redirect(
                "receptionist:receptionist_invoice_detail",
                pk=existing_invoice.pk
            )

        if request.method == "POST":

            form = InvoiceCreateForm(request.POST)

            if form.is_valid():

                consultation_fee = (
                    appointment.doctor.consultation_fee or Decimal("0.00")
                )

                lab_fee = form.cleaned_data["lab_fee"]
                other_charges = form.cleaned_data["other_charges"]

                # Calculate patient payable amount
                total_amount = (
                    consultation_fee +
                    lab_fee +
                    other_charges
                )

                # Calculate doctor commission separately
                commission_percentage = (
                    appointment.doctor.op_commission_percentage
                    or Decimal("0.00")
                )

                commission_amount = (
                    consultation_fee * commission_percentage
                    / Decimal("100")
                ).quantize(Decimal("0.01"))

                # Create invoice
                invoice = Invoice.objects.create(
                    hospital=hospital,
                    appointment=appointment,
                    patient=appointment.patient,
                    consultation_fee=consultation_fee,
                    lab_fee=lab_fee,
                    other_charges=other_charges,
                    total_amount=total_amount,
                    doctor_commission_percentage=commission_percentage,
                    doctor_commission_amount=commission_amount,
                    payment_status="Pending",
                )

                messages.success(
                    request,
                    "Invoice generated successfully."
                )

                return redirect(
                    "receptionist:receptionist_invoice_detail",
                    pk=invoice.pk
                )

        else:
            form = InvoiceCreateForm()

    context = {
        "hospital": hospital,
        "appointment": appointment,
        "form": form,
    }

    return render(
        request,
        "rec_invoice_form.html",
        context
    )
@require_POST
def receptionist_mark_invoice_paid(request, pk):

    hospital = get_selected_hospital(request)

    invoice = get_object_or_404(
        Invoice,
        pk=pk,
        hospital=hospital
    )

    if invoice.payment_status == "Pending":

        invoice.payment_status = "Paid"
        invoice.save(update_fields=["payment_status"])

        messages.success(request, "Invoice marked as paid successfully.")

    else:

        messages.warning(request, "This invoice cannot be marked as paid.")

    return redirect(
        "receptionist:receptionist_invoice_detail",
        pk=invoice.pk
    )