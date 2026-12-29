from datetime import date, datetime, time, timedelta
from decimal import Decimal

import factory

from accounts.tests.factories import UserFactory
from clinic.timezones import KATHMANDU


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


class WeeklyScheduleFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = "clinic.WeeklySchedule"

    doctor = factory.LazyFunction(DoctorFactory)
    weekday = 0  # Monday
    start_time = time(9, 0)
    end_time = time(12, 0)
    slot_minutes = 30


class TimeOffFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = "clinic.TimeOff"

    doctor = factory.LazyFunction(DoctorFactory)
    start_date = date(2027, 1, 11)
    end_date = date(2027, 1, 13)
    reason = "Conference"


class AppointmentFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = "clinic.Appointment"

    patient = factory.SubFactory(PatientFactory)
    doctor = factory.SubFactory(DoctorFactory)
    start = datetime(2027, 1, 4, 9, 0, tzinfo=KATHMANDU)
    end = factory.LazyAttribute(lambda o: o.start + timedelta(minutes=30))
    status = "booked"
    reason = "Check-up"
    created_by = factory.SubFactory(UserFactory)
