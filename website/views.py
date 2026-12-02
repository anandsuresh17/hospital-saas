from django.shortcuts import render
from platform_admin.models import Hospital


def home(request):
    hospitals = Hospital.objects.filter(is_active=True).order_by('name')

    return render(request, 'home.html', {
        'hospitals': hospitals
    })