import pytest
from django.db.models import ProtectedError

from accounts.tests.factories import UserFactory
from clinic.tests.factories import (
    AppointmentFactory,
    DepartmentFactory,
    DoctorFactory,
    PatientFactory,
)

pytestmark = pytest.mark.django_db


def test_a_department_with_doctors_cannot_be_deleted():
    doctor = DoctorFactory()

    with pytest.raises(ProtectedError):
        doctor.department.delete()


def test_the_login_of_a_doctor_cannot_be_deleted():
    doctor = DoctorFactory()

    with pytest.raises(ProtectedError):
        doctor.user.delete()


def test_an_empty_department_can_be_deleted():
    department = DepartmentFactory()

    department.delete()


def test_deleting_the_login_of_a_patient_keeps_the_patient():
    patient = PatientFactory(user=UserFactory())

    patient.user.delete()

    patient.refresh_from_db()
    assert patient.user is None


def test_a_patient_with_appointments_cannot_be_deleted():
    appointment = AppointmentFactory()

    with pytest.raises(ProtectedError):
        appointment.patient.delete()


def test_a_doctor_with_appointments_cannot_be_deleted():
    appointment = AppointmentFactory()

    with pytest.raises(ProtectedError):
        appointment.doctor.delete()


def test_the_user_who_booked_an_appointment_cannot_be_deleted():
    appointment = AppointmentFactory()

    with pytest.raises(ProtectedError):
        appointment.created_by.delete()
