import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'myproject.settings')
django.setup()

from platform_admin.models import Hospital
from django.utils.text import slugify

for hospital in Hospital.objects.all():
    base_slug = slugify(hospital.name)
    slug = base_slug
    counter = 1

    while Hospital.objects.filter(slug=slug).exclude(pk=hospital.pk).exists():
        slug = f"{base_slug}-{counter}"
        counter += 1

    hospital.slug = slug
    hospital.save(update_fields=['slug'])

    print(hospital.name, "->", hospital.slug)