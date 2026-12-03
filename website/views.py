
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.urls import reverse

from platform_admin.models import Hospital, Doctor


def home(request):
    hospitals = Hospital.objects.filter(
        is_active=True
    ).order_by('name')

    doctors = Doctor.objects.filter(
        hospital__is_active=True
    ).select_related(
        'user', 'hospital'
    ).order_by(
        'user__first_name', 'user__last_name'
    )

    if request.method == 'POST':

        hospital_id = request.POST.get('hospital_id')
        role = request.POST.get('role')
        doctor_id = request.POST.get('doctor_id')

        # Validate hospital selection
        if not hospital_id:
            messages.error(request, 'Please select a hospital.')
            return redirect('home')

        hospital = get_object_or_404(
            Hospital,
            pk=hospital_id,
            is_active=True
        )

        # No role selected: visit public hospital website
        if not role:
            request.session.pop('selected_hospital_id', None)
            request.session.pop('selected_doctor_id', None)

            return redirect(
                'hospital_site_home',
                hospital_slug=hospital.slug
            )

        # Store selected hospital
        request.session['selected_hospital_id'] = hospital.id

        # Hospital Admin
        if role == 'hospital_admin':
            request.session.pop('selected_doctor_id', None)

            return redirect('hospital_admin_dashboard')

        # Receptionist
        elif role == 'receptionist':
            request.session.pop('selected_doctor_id', None)

            return redirect(
                'receptionist:receptionist_dashboard'
            )

        # Doctor
        elif role == 'doctor':

            if not doctor_id:
                messages.error(
                    request,
                    'Please select a doctor.'
                )
                return redirect('home')

            doctor = get_object_or_404(
                Doctor,
                pk=doctor_id,
                hospital=hospital
            )

            request.session['selected_doctor_id'] = doctor.id

            return redirect('doctor_dashboard')

        else:
            messages.error(request, 'Invalid role selected.')
            return redirect('home')

    return render(request, 'home.html', {
        'hospitals': hospitals,
        'doctors': doctors
    })
