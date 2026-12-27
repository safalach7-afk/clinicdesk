from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from accounts.tests.factories import UserFactory
from clinic.tests.factories import DepartmentFactory, DoctorFactory

pytestmark = pytest.mark.django_db

BAD_FEES = [Decimal("-1"), Decimal("-0.01"), Decimal("10000.01"), Decimal("20000")]
GOOD_FEES = [Decimal("0"), Decimal("500.50"), Decimal("10000")]


def build_doctor(**kwargs):
    """An unsaved doctor whose user and department are saved, ready for full_clean()."""
    return DoctorFactory.build(user=UserFactory(), department=DepartmentFactory(), **kwargs)


@pytest.mark.parametrize("fee", BAD_FEES)
def test_database_refuses_a_fee_outside_the_range(fee):
    with pytest.raises(IntegrityError), transaction.atomic():
        DoctorFactory(consultation_fee=fee)


@pytest.mark.parametrize("fee", GOOD_FEES)
def test_database_accepts_a_fee_inside_the_range(fee):
    doctor = DoctorFactory(consultation_fee=fee)

    doctor.refresh_from_db()
    assert doctor.consultation_fee == fee


@pytest.mark.parametrize("fee", BAD_FEES)
def test_full_clean_refuses_a_fee_outside_the_range(fee):
    with pytest.raises(ValidationError):
        build_doctor(consultation_fee=fee).full_clean()


def test_a_valid_doctor_passes_full_clean():
    build_doctor().full_clean()


@pytest.mark.parametrize("number", ["12ab", "12 34", "-123", ""])
def test_database_refuses_an_nmc_number_that_is_not_only_digits(number):
    with pytest.raises(IntegrityError), transaction.atomic():
        DoctorFactory(nmc_number=number)


@pytest.mark.parametrize("number", ["12ab", "12 34", "123\n"])
def test_full_clean_refuses_an_nmc_number_that_is_not_only_digits(number):
    with pytest.raises(ValidationError):
        build_doctor(nmc_number=number).full_clean()


def test_database_refuses_a_duplicate_nmc_number():
    DoctorFactory(nmc_number="12345")

    with pytest.raises(IntegrityError), transaction.atomic():
        DoctorFactory(nmc_number="12345")


def test_database_refuses_two_doctors_for_one_user():
    user = UserFactory()
    DoctorFactory(user=user)

    with pytest.raises(IntegrityError), transaction.atomic():
        DoctorFactory(user=user)
