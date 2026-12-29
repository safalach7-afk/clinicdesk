from datetime import UTC, date, datetime, time, timedelta

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction

from clinic.models import Appointment
from clinic.tests.factories import AppointmentFactory, DoctorFactory, PatientFactory
from clinic.timezones import KATHMANDU

pytestmark = pytest.mark.django_db

DAY = date(2027, 1, 4)

# An existing appointment from 09:00 to 10:00 is compared with these new ones.
CLASHES = [
    pytest.param("09:00", "10:00", id="equal"),
    pytest.param("09:00", "09:30", id="same-start"),
    pytest.param("09:30", "10:30", id="overlaps-the-end"),
    pytest.param("08:30", "09:30", id="overlaps-the-start"),
    pytest.param("09:15", "09:45", id="inside"),
    pytest.param("08:00", "11:00", id="around"),
]
NO_CLASH = [
    pytest.param("08:00", "09:00", id="touching-before"),
    pytest.param("10:00", "11:00", id="touching-after"),
    pytest.param("11:00", "12:00", id="after"),
]


def at(text, day=DAY):
    return datetime.combine(day, time.fromisoformat(text), tzinfo=KATHMANDU)


def book(start, end, **kwargs):
    return AppointmentFactory(start=at(start), end=at(end), **kwargs)


# ---------- doctor ----------


@pytest.mark.parametrize(("start", "end"), CLASHES)
def test_database_refuses_an_overlap_for_the_same_doctor(start, end):
    doctor = DoctorFactory()
    book("09:00", "10:00", doctor=doctor)

    with pytest.raises(IntegrityError), transaction.atomic():
        book(start, end, doctor=doctor)  # a different patient: only the doctor clashes


@pytest.mark.parametrize(("start", "end"), NO_CLASH)
def test_touching_or_separate_appointments_of_one_doctor_are_allowed(start, end):
    doctor = DoctorFactory()
    book("09:00", "10:00", doctor=doctor)

    assert book(start, end, doctor=doctor).pk is not None


def test_15_minute_appointments_back_to_back_are_allowed():
    doctor = DoctorFactory()
    book("09:00", "09:15", doctor=doctor)

    assert book("09:15", "09:30", doctor=doctor).pk is not None


def test_two_doctors_at_the_same_time_are_fine():
    book("09:00", "10:00")

    assert book("09:00", "10:00").pk is not None  # new doctor and new patient


# ---------- patient ----------


@pytest.mark.parametrize(("start", "end"), CLASHES)
def test_database_refuses_an_overlap_for_the_same_patient(start, end):
    patient = PatientFactory()
    book("09:00", "10:00", patient=patient)

    with pytest.raises(IntegrityError), transaction.atomic():
        book(start, end, patient=patient)  # another doctor: only the patient clashes


@pytest.mark.parametrize(("start", "end"), NO_CLASH)
def test_touching_or_separate_appointments_of_one_patient_are_allowed(start, end):
    patient = PatientFactory()
    book("09:00", "10:00", patient=patient)

    assert book(start, end, patient=patient).pk is not None


# ---------- status ----------


def test_a_cancelled_appointment_frees_the_time():
    doctor = DoctorFactory()
    patient = PatientFactory()
    book("09:00", "10:00", doctor=doctor, patient=patient, status="cancelled")

    assert book("09:00", "10:00", doctor=doctor, patient=patient).pk is not None


def test_a_new_cancelled_appointment_never_blocks():
    doctor = DoctorFactory()
    book("09:00", "10:00", doctor=doctor)

    assert book("09:00", "10:00", doctor=doctor, status="cancelled").pk is not None


@pytest.mark.parametrize("status", ["booked", "confirmed", "checked_in", "completed", "no_show"])
def test_every_status_except_cancelled_blocks_the_time(status):
    doctor = DoctorFactory()
    book("09:00", "10:00", doctor=doctor, status=status)

    with pytest.raises(IntegrityError), transaction.atomic():
        book("09:30", "10:30", doctor=doctor)


def test_uncancelling_into_a_taken_time_is_refused():
    doctor = DoctorFactory()
    cancelled = book("09:00", "10:00", doctor=doctor, status="cancelled")
    book("09:00", "10:00", doctor=doctor)

    cancelled.status = "booked"

    with pytest.raises(IntegrityError), transaction.atomic():
        cancelled.save()


# ---------- other constraints ----------


@pytest.mark.parametrize(("start", "end"), [("10:00", "10:00"), ("10:00", "09:00")])
def test_database_refuses_an_end_that_is_not_after_the_start(start, end):
    with pytest.raises(IntegrityError), transaction.atomic():
        book(start, end)


def test_full_clean_refuses_an_end_that_is_not_after_the_start():
    appointment = AppointmentFactory.build(start=at("10:00"), end=at("09:00"))

    with pytest.raises(ValidationError) as excinfo:
        appointment.full_clean()

    assert "end" in excinfo.value.error_dict


def test_the_btree_gist_extension_exists():
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1 FROM pg_extension WHERE extname = 'btree_gist'")
        assert cursor.fetchone() is not None


def test_str_shows_the_local_time():
    appointment = book("09:00", "09:30")

    assert "2027-01-04 09:00" in str(appointment)


# ---------- queryset ----------


def test_active_leaves_out_cancelled_appointments():
    kept = book("09:00", "10:00")
    book("11:00", "12:00", status="cancelled")

    assert list(Appointment.objects.active()) == [kept]


def test_upcoming_returns_active_appointments_from_now_on_earliest_first():
    book("08:00", "08:30")  # in the past
    late = book("11:00", "11:30")
    early = book("10:00", "10:30")
    book("12:00", "12:30", status="cancelled")

    result = list(Appointment.objects.upcoming(at("09:00")))

    assert result == [early, late]


def test_overlapping_follows_the_half_open_rule():
    inside = book("09:00", "10:00")
    book("08:00", "09:00")  # touches the start
    book("10:00", "11:00")  # touches the end

    result = list(Appointment.objects.overlapping(at("09:00"), at("10:00")))

    assert result == [inside]


def day_appointment(text, day):
    # Each one gets its own doctor and patient, so only the dates matter here.
    return AppointmentFactory(start=at(text, day), end=at(text, day) + timedelta(minutes=5))


def test_for_local_day_includes_00_10_and_excludes_23_59_of_the_day_before():
    before = day_appointment("23:59", DAY - timedelta(days=1))
    midnight = day_appointment("00:00", DAY)
    first = day_appointment("00:10", DAY)
    last = day_appointment("23:59", DAY)
    after = day_appointment("00:00", DAY + timedelta(days=1))

    result = set(Appointment.objects.for_local_day(DAY))

    assert result == {midnight, first, last}
    assert before not in result
    assert after not in result


def test_00_10_in_kathmandu_is_still_the_day_before_in_utc():
    # This is why start__date on a UTC column would give the wrong day.
    first = day_appointment("00:10", DAY)

    assert first.start.astimezone(UTC).date() == DAY - timedelta(days=1)
    assert first in Appointment.objects.for_local_day(DAY)


def test_for_local_day_does_not_use_a_date_cast():
    sql = str(Appointment.objects.for_local_day(DAY).query).lower()

    assert "::date" not in sql
