from datetime import time

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from clinic.models import WeeklySchedule
from clinic.tests.factories import DoctorFactory, WeeklyScheduleFactory

pytestmark = pytest.mark.django_db

MONDAY = WeeklySchedule.Weekday.MONDAY
TUESDAY = WeeklySchedule.Weekday.TUESDAY


def t(text):
    return time.fromisoformat(text)


# ---------- database constraints (plain save(), no Python checks) ----------


@pytest.mark.parametrize(("start", "end"), [("10:00", "09:00"), ("09:00", "09:00")])
def test_database_refuses_an_end_that_is_not_after_the_start(start, end):
    with pytest.raises(IntegrityError), transaction.atomic():
        WeeklyScheduleFactory(start_time=t(start), end_time=t(end))


@pytest.mark.parametrize("minutes", [0, 5, 12, 25, 45, 60])
def test_database_refuses_a_slot_length_that_is_not_allowed(minutes):
    with pytest.raises(IntegrityError), transaction.atomic():
        WeeklyScheduleFactory(slot_minutes=minutes)


@pytest.mark.parametrize("minutes", [10, 15, 20, 30])
def test_database_accepts_the_allowed_slot_lengths(minutes):
    schedule = WeeklyScheduleFactory(slot_minutes=minutes)

    assert schedule.pk is not None


@pytest.mark.parametrize(
    ("start", "end"),
    [("05:59", "09:00"), ("20:00", "21:01"), ("05:00", "05:30"), ("21:00", "21:30")],
)
def test_database_refuses_hours_outside_06_to_21(start, end):
    with pytest.raises(IntegrityError), transaction.atomic():
        WeeklyScheduleFactory(start_time=t(start), end_time=t(end))


def test_database_accepts_the_whole_allowed_day():
    assert WeeklyScheduleFactory(start_time=t("06:00"), end_time=t("21:00")).pk is not None


@pytest.mark.parametrize("weekday", [-1, 7])
def test_database_refuses_a_weekday_outside_0_to_6(weekday):
    with pytest.raises(IntegrityError), transaction.atomic():
        WeeklyScheduleFactory(weekday=weekday)


# ---------- clean(): overlapping blocks ----------


@pytest.mark.parametrize(
    ("start", "end", "allowed"),
    [
        pytest.param("06:00", "08:00", True, id="before"),
        pytest.param("08:00", "09:00", True, id="touching-before"),
        pytest.param("12:00", "14:00", True, id="touching-after"),
        pytest.param("13:00", "15:00", True, id="after"),
        pytest.param("08:00", "10:00", False, id="overlaps-the-start"),
        pytest.param("11:00", "13:00", False, id="overlaps-the-end"),
        pytest.param("10:00", "11:00", False, id="inside"),
        pytest.param("08:00", "13:00", False, id="around"),
        pytest.param("09:00", "12:00", False, id="equal"),
    ],
)
def test_overlap_rules(start, end, allowed):
    existing = WeeklyScheduleFactory(start_time=t("09:00"), end_time=t("12:00"), weekday=MONDAY)
    new = WeeklyScheduleFactory.build(
        doctor=existing.doctor, weekday=MONDAY, start_time=t(start), end_time=t(end)
    )

    if allowed:
        new.full_clean()
    else:
        with pytest.raises(ValidationError):
            new.full_clean()


def test_saving_the_same_row_again_does_not_clash_with_itself():
    schedule = WeeklyScheduleFactory(start_time=t("09:00"), end_time=t("12:00"))

    schedule.full_clean()


def test_editing_a_row_inside_its_own_time_does_not_clash_with_itself():
    schedule = WeeklyScheduleFactory(start_time=t("09:00"), end_time=t("12:00"))

    schedule.end_time = t("11:00")

    schedule.full_clean()


def test_editing_a_row_into_another_block_is_refused():
    first = WeeklyScheduleFactory(start_time=t("09:00"), end_time=t("12:00"))
    second = WeeklyScheduleFactory(doctor=first.doctor, start_time=t("14:00"), end_time=t("17:00"))

    second.start_time = t("11:00")

    with pytest.raises(ValidationError):
        second.full_clean()


def test_same_hours_on_another_weekday_are_allowed():
    existing = WeeklyScheduleFactory(weekday=MONDAY)

    WeeklyScheduleFactory.build(doctor=existing.doctor, weekday=TUESDAY).full_clean()


def test_same_hours_for_another_doctor_are_allowed():
    WeeklyScheduleFactory(weekday=MONDAY)

    WeeklyScheduleFactory.build(doctor=DoctorFactory(), weekday=MONDAY).full_clean()


# ---------- clean(): block length ----------


@pytest.mark.parametrize(
    ("start", "end", "slot", "allowed"),
    [
        pytest.param("09:00", "10:00", 30, True, id="1h-in-30"),
        pytest.param("09:00", "10:00", 20, True, id="1h-in-20"),
        pytest.param("09:00", "09:45", 15, True, id="45min-in-15"),
        pytest.param("09:00", "09:10", 10, True, id="10min-in-10"),
        pytest.param("09:00", "09:50", 30, False, id="50min-in-30"),
        pytest.param("09:00", "09:45", 30, False, id="45min-in-30"),
        pytest.param("09:00", "09:15", 20, False, id="15min-in-20"),
    ],
)
def test_block_length_must_be_a_whole_number_of_slots(start, end, slot, allowed):
    schedule = WeeklyScheduleFactory.build(start_time=t(start), end_time=t(end), slot_minutes=slot)

    if allowed:
        schedule.full_clean()
    else:
        with pytest.raises(ValidationError) as excinfo:
            schedule.full_clean()
        assert "end_time" in excinfo.value.error_dict


def test_full_clean_also_reports_the_check_constraints():
    schedule = WeeklyScheduleFactory.build(start_time=t("10:00"), end_time=t("09:00"))

    with pytest.raises(ValidationError):
        schedule.full_clean()


def test_full_clean_refuses_a_slot_length_that_is_not_a_choice():
    schedule = WeeklyScheduleFactory.build(slot_minutes=25)

    with pytest.raises(ValidationError) as excinfo:
        schedule.full_clean()

    assert "slot_minutes" in excinfo.value.error_dict


def test_str_shows_weekday_and_hours():
    schedule = WeeklyScheduleFactory(start_time=t("09:00"), end_time=t("12:00"))

    text = str(schedule)

    assert "Monday" in text
    assert "09:00-12:00" in text
