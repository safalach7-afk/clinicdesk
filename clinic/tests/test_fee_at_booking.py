from datetime import datetime
from decimal import Decimal

import pytest
from django.db import IntegrityError, transaction

from clinic.tests.factories import AppointmentFactory, DoctorFactory
from clinic.timezones import KATHMANDU

pytestmark = pytest.mark.django_db


def test_a_new_appointment_copies_the_fee_of_the_doctor():
    doctor = DoctorFactory(consultation_fee=Decimal("500.00"))

    appointment = AppointmentFactory(doctor=doctor)

    appointment.refresh_from_db()
    assert appointment.fee_at_booking == Decimal("500.00")


def test_changing_the_fee_of_a_doctor_does_not_change_old_appointments():
    doctor = DoctorFactory(consultation_fee=Decimal("500.00"))
    old = AppointmentFactory(doctor=doctor)

    doctor.consultation_fee = Decimal("800.00")
    doctor.save()
    newer = AppointmentFactory(doctor=doctor, start=datetime(2027, 1, 4, 11, 0, tzinfo=KATHMANDU))

    old.refresh_from_db()
    newer.refresh_from_db()
    assert old.fee_at_booking == Decimal("500.00")
    assert newer.fee_at_booking == Decimal("800.00")


def test_an_explicit_fee_is_kept_even_when_it_is_zero():
    doctor = DoctorFactory(consultation_fee=Decimal("500.00"))

    appointment = AppointmentFactory(doctor=doctor, fee_at_booking=Decimal("0"))

    appointment.refresh_from_db()
    assert appointment.fee_at_booking == Decimal("0")


def test_saving_again_does_not_copy_the_fee_again():
    doctor = DoctorFactory(consultation_fee=Decimal("500.00"))
    appointment = AppointmentFactory(doctor=doctor)
    doctor.consultation_fee = Decimal("900.00")
    doctor.save()

    appointment.reason = "Changed reason"
    appointment.save()

    appointment.refresh_from_db()
    assert appointment.fee_at_booking == Decimal("500.00")


def test_database_refuses_a_negative_fee():
    with pytest.raises(IntegrityError), transaction.atomic():
        AppointmentFactory(fee_at_booking=Decimal("-1"))
