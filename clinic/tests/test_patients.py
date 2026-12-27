from datetime import date, timedelta

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from accounts.tests.factories import UserFactory
from clinic.models import Patient
from clinic.tests.factories import PatientFactory

pytestmark = pytest.mark.django_db

DOB = date(1990, 5, 17)


def test_database_refuses_the_same_person_in_another_letter_case():
    PatientFactory(full_name="Asha Sharma", phone="9841234567", date_of_birth=DOB)

    with pytest.raises(IntegrityError), transaction.atomic():
        Patient(full_name="ASHA SHARMA", phone="9841234567", date_of_birth=DOB, sex="F").save()


def test_same_name_with_another_phone_is_allowed():
    PatientFactory(full_name="Asha Sharma", phone="9841234567", date_of_birth=DOB)

    PatientFactory(full_name="Asha Sharma", phone="9851234567", date_of_birth=DOB)


def test_full_clean_refuses_a_duplicate_patient():
    PatientFactory(full_name="Asha Sharma", phone="9841234567", date_of_birth=DOB)
    twin = PatientFactory.build(full_name="asha sharma", phone="9841234567", date_of_birth=DOB)

    with pytest.raises(ValidationError):
        twin.full_clean()


@pytest.mark.parametrize(
    "bad_phone",
    ["1234567890", "9641234567", "0000000000", "984123456", "98412a4567"],
)
def test_database_refuses_a_bad_phone(bad_phone):
    with pytest.raises(IntegrityError), transaction.atomic():
        PatientFactory(phone=bad_phone)


def test_full_clean_normalises_the_phone():
    patient = PatientFactory.build(phone="+977 984-1234567")

    patient.full_clean()

    assert patient.phone == "9841234567"


@pytest.mark.parametrize("bad_phone", ["", "12345", "+91 9841234567", "984abc4567"])
def test_full_clean_refuses_a_bad_phone(bad_phone):
    patient = PatientFactory.build(phone=bad_phone)

    with pytest.raises(ValidationError) as excinfo:
        patient.full_clean()

    assert "phone" in excinfo.value.error_dict


def test_future_date_of_birth_is_refused():
    patient = PatientFactory.build(date_of_birth=timezone.localdate() + timedelta(days=1))

    with pytest.raises(ValidationError) as excinfo:
        patient.full_clean()

    assert "date_of_birth" in excinfo.value.error_dict


def test_date_of_birth_more_than_120_years_ago_is_refused():
    patient = PatientFactory.build(date_of_birth=date(1800, 1, 1))

    with pytest.raises(ValidationError) as excinfo:
        patient.full_clean()

    assert "date_of_birth" in excinfo.value.error_dict


def test_a_baby_born_today_is_allowed():
    PatientFactory.build(date_of_birth=timezone.localdate()).full_clean()


def test_sex_must_be_one_of_the_choices():
    with pytest.raises(ValidationError) as excinfo:
        PatientFactory.build(sex="X").full_clean()

    assert "sex" in excinfo.value.error_dict


def test_patient_without_a_login_is_allowed_and_gets_timestamps():
    patient = PatientFactory(user=None)

    patient.full_clean()
    assert patient.user is None
    assert patient.created_at is not None
    assert patient.updated_at is not None


def test_one_user_cannot_be_two_patients():
    user = UserFactory()
    PatientFactory(user=user)

    with pytest.raises(IntegrityError), transaction.atomic():
        PatientFactory(user=user)
