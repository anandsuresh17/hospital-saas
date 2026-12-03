from django import forms

from platform_admin.models import (
    Patient,
    HospitalPatient,
    Department,
    Doctor,
    Appointment,
    DoctorAvailability,
        Invoice,

)


# --------------------------------------------------
# PATIENT REGISTRATION FORM
# --------------------------------------------------

class PatientRegistrationForm(forms.Form):

    first_name = forms.CharField(max_length=150)
    last_name = forms.CharField(max_length=150, required=False)
    email = forms.EmailField(required=False)

    date_of_birth = forms.DateField(
        widget=forms.DateInput(attrs={"type": "date"})
    )

    gender = forms.ChoiceField(
        choices=Patient.GENDER_CHOICES
    )

    contact_number = forms.CharField(max_length=15)
    address = forms.CharField(widget=forms.Textarea)

    blood_group = forms.ChoiceField(
        choices=Patient.BLOOD_GROUP_CHOICES,
        required=False
    )

    emergency_contact = forms.CharField(
        max_length=15,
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
        widget=forms.DateInput(attrs={"type": "date"})
    )

    gender = forms.ChoiceField(
        choices=Patient.GENDER_CHOICES
    )

    contact_number = forms.CharField(max_length=15)
    address = forms.CharField(widget=forms.Textarea)

    blood_group = forms.ChoiceField(
        choices=Patient.BLOOD_GROUP_CHOICES,
        required=False
    )

    emergency_contact = forms.CharField(
        max_length=15,
        required=False
    )


# --------------------------------------------------
# APPOINTMENT FORM
# --------------------------------------------------

class AppointmentForm(forms.ModelForm):

    time = forms.ChoiceField(
        required=True,
        choices=[("", "Check available times first")],
        widget=forms.Select(attrs={
            "class": "form-select",
            "id": "id_time",
        })
    )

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
            "patient": forms.Select(attrs={
                "class": "form-select",
            }),

            "department": forms.Select(attrs={
                "class": "form-select",
            }),

            "doctor": forms.Select(attrs={
                "class": "form-select",
            }),

            "date": forms.DateInput(attrs={
                "type": "date",
                "class": "form-control",
            }),

            "reason": forms.Textarea(attrs={
                "rows": 3,
                "class": "form-control",
            }),

            "status": forms.HiddenInput(),
        }

    def __init__(
        self,
        *args,
        hospital=None,
        available_slots=None,
        **kwargs
    ):
        super().__init__(*args, **kwargs)

        self.hospital = hospital

        if hospital:

            self.fields["patient"].queryset = (
                HospitalPatient.objects.filter(
                    hospital=hospital,
                    is_active=True
                ).select_related(
                    "patient__user"
                )
            )

            self.fields["department"].queryset = (
                Department.objects.filter(
                    hospital=hospital,
                    is_active=True
                )
            )

            self.fields["doctor"].queryset = (
                Doctor.objects.filter(
                    hospital=hospital
                ).select_related(
                    "user",
                    "department"
                )
            )

        choices = [
            ("", "Select appointment time")
        ]

        if available_slots:
            choices += [
                (slot["value"], slot["label"])
                for slot in available_slots
            ]

        self.fields["time"].choices = choices

        if not self.instance.pk:
            self.initial["status"] = "Pending"

    def clean(self):

        cleaned_data = super().clean()

        patient = cleaned_data.get("patient")
        department = cleaned_data.get("department")
        doctor = cleaned_data.get("doctor")
        selected_date = cleaned_data.get("date")

        if patient and self.hospital:
            if patient.hospital_id != self.hospital.id:
                self.add_error(
                    "patient",
                    "Please select a patient registered with this hospital."
                )

        if department and self.hospital:
            if department.hospital_id != self.hospital.id:
                self.add_error(
                    "department",
                    "Please select a valid department."
                )

        if doctor and self.hospital:
            if doctor.hospital_id != self.hospital.id:
                self.add_error(
                    "doctor",
                    "Please select a doctor from this hospital."
                )

        if doctor and department:
            if doctor.department_id != department.id:
                self.add_error(
                    "doctor",
                    "The selected doctor does not belong to this department."
                )

        if selected_date and doctor:

            availability_exists = DoctorAvailability.objects.filter(
                doctor=doctor,
                day=selected_date.weekday(),
                is_available=True
            ).exists()

            if not availability_exists:
                self.add_error(
                    "date",
                    "This doctor is not available on the selected weekday."
                )

        return cleaned_data
    # --------------------------------------------------
# INVOICE CREATION FORM
# --------------------------------------------------

class InvoiceCreateForm(forms.Form):

    lab_fee = forms.DecimalField(
        max_digits=10,
        decimal_places=2,
        min_value=0,
        initial=0,
        widget=forms.NumberInput(attrs={
            "class": "form-control",
            "step": "0.01",
            "min": "0",
        })
    )

    other_charges = forms.DecimalField(
        max_digits=10,
        decimal_places=2,
        min_value=0,
        initial=0,
        widget=forms.NumberInput(attrs={
            "class": "form-control",
            "step": "0.01",
            "min": "0",
        })
    )