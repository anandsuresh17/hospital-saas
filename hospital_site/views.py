
from django.shortcuts import render, get_object_or_404
from platform_admin.models import Hospital,Doctor


def home(request, hospital_slug):
    hospital = get_object_or_404(
        Hospital,
        slug=hospital_slug,
        is_active=True
    )
    return render(request, 'hs_home.html', {'hospital': hospital})


def about(request, hospital_slug):
    hospital = get_object_or_404(
        Hospital,
        slug=hospital_slug,
        is_active=True
    )
    return render(request, 'hs_about.html', {'hospital': hospital})


def departments(request, hospital_slug):
    hospital = get_object_or_404(
        Hospital,
        slug=hospital_slug,
        is_active=True
    )
    return render(request, 'hs_departments.html', {'hospital': hospital})


def doctors(request, hospital_slug):
    hospital = get_object_or_404(
        Hospital,
        slug=hospital_slug,
        is_active=True
    )

    doctors = Doctor.objects.filter(hospital=hospital)

    return render(request, 'hs_doctors.html', {
        'hospital': hospital,
        'doctors': doctors
    })


def appointment_form(request, hospital_slug):
    hospital = get_object_or_404(
        Hospital,
        slug=hospital_slug,
        is_active=True
    )
    return render(request, 'hs_appointment_form.html', {'hospital': hospital})


def contact(request, hospital_slug):
    hospital = get_object_or_404(
        Hospital,
        slug=hospital_slug,
        is_active=True
    )
    return render(request, 'hs_contact.html', {'hospital': hospital})
