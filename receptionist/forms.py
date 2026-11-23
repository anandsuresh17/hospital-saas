
from django import forms

from platform_admin.models import (
    Patient,
    HospitalPatient,
    Department,
    Doctor,
    Appointment,
)


# --------------------------------------------------
# PATIENT REGISTRATION FORM
# --------------------------------------------------

class PatientRegistrationForm(forms.Form):

    first_name = forms.CharField(max_length=150)
    last_name = forms.CharField(max_length=150, required=False)
    email = forms.EmailField(required=False)

    date_of_birth = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={"type": "date"})
    )

    gender = forms.ChoiceField(
        choices=[("", "Select Gender")] + Patient.GENDER_CHOICES,
        required=False
    )

    contact_number = forms.CharField(max_length=20)

    address = forms.CharField(
        widget=forms.Textarea(attrs={"rows": 3}),
        required=False
    )

    blood_group = forms.CharField(
        max_length=5,
        required=False
    )

    emergency_contact = forms.CharField(
        max_length=20,
        required=False
    )


# --------------------------------------------------
# PATIENT UPDATE FORM
# --------------------------------------------------

class PatientUpdateForm(forms.Form):

    first_name = forms.CharField(max_length=150)
    last_name = forms.CharField(max_length=150, required=False)
    email = forms.EmailField(required=False)

    date_of_birth = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={"type": "date"})
    )

    gender = forms.ChoiceField(
        choices=[("", "Select Gender")] + Patient.GENDER_CHOICES,
        required=False
    )

    contact_number = forms.CharField(
        max_length=20,
        required=False
    )

    address = forms.CharField(
        widget=forms.Textarea(attrs={"rows": 3}),
        required=False
    )

    blood_group = forms.CharField(
        max_length=5,
        required=False
    )

    emergency_contact = forms.CharField(
        max_length=20,
        required=False
    )


# --------------------------------------------------
# APPOINTMENT FORM
# --------------------------------------------------

class AppointmentForm(forms.ModelForm):

    class Meta:
        model = Appointment

        fields = [
            "patient",
            "department",
            "doctor",
            "date",
            "time",
            "reason",
            "status",
        ]

        widgets = {
            "date": forms.DateInput(
                attrs={"type": "date"}
            ),

            "time": forms.TimeInput(
                attrs={"type": "time"}
            ),

            "reason": forms.Textarea(
                attrs={"rows": 3}
            ),

            "status": forms.HiddenInput(),
        }

    def __init__(self, *args, hospital=None, **kwargs):

        super().__init__(*args, **kwargs)

        self.hospital = hospital

        self.fields["patient"].queryset = HospitalPatient.objects.none()
        self.fields["department"].queryset = Department.objects.none()
        self.fields["doctor"].queryset = Doctor.objects.none()

        # Default status for newly created appointments
        if not self.instance.pk:
            self.fields["status"].initial = "Pending"

        if hospital:

            self.fields["patient"].queryset = (
                HospitalPatient.objects
                .filter(hospital=hospital)
                .select_related("patient__user")
            )

            self.fields["department"].queryset = Department.objects.filter(
                hospital=hospital,
                is_active=True
            )

            self.fields["doctor"].queryset = Doctor.objects.filter(
                hospital=hospital
            ).select_related(
                "user",
                "department"
            )

    def clean(self):

        cleaned_data = super().clean()

        patient = cleaned_data.get("patient")
        department = cleaned_data.get("department")
        doctor = cleaned_data.get("doctor")

        if self.hospital:

            if patient and patient.hospital_id != self.hospital.id:
                self.add_error(
                    "patient",
                    "Invalid patient selection."
                )

            if department and department.hospital_id != self.hospital.id:
                self.add_error(
                    "department",
                    "Invalid department selection."
                )

            if doctor and doctor.hospital_id != self.hospital.id:
                self.add_error(
                    "doctor",
                    "Invalid doctor selection."
                )

        if doctor and department:

            if doctor.department_id != department.id:
                self.add_error(
                    "doctor",
                    "The selected doctor does not belong to this department."
                )

        return cleaned_data
