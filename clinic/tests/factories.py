from datetime import date
from decimal import Decimal

import factory

from accounts.tests.factories import UserFactory


class DepartmentFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = "clinic.Department"

    name = factory.Sequence(lambda n: f"Department {n}")
    slug = factory.Sequence(lambda n: f"department-{n}")
    is_active = True


class DoctorFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = "clinic.Doctor"

    user = factory.SubFactory(UserFactory)
    department = factory.SubFactory(DepartmentFactory)
    nmc_number = factory.Sequence(lambda n: str(10000 + n))
    consultation_fee = Decimal("500.00")
    bio = "Experienced doctor."
    is_active = True


class PatientFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = "clinic.Patient"

    user = None
    full_name = factory.Sequence(lambda n: f"Patient {n}")
    phone = factory.Sequence(lambda n: f"98{n % 100_000_000:08d}")
    date_of_birth = date(1990, 1, 1)
    sex = "F"
