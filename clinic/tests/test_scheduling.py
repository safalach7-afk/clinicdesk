from datetime import UTC, date, time, timedelta

import pytest

from clinic.scheduling import KATHMANDU, slots_for
from clinic.tests.factories import DoctorFactory, TimeOffFactory, WeeklyScheduleFactory

pytestmark = pytest.mark.django_db

MONDAY = date(2027, 1, 4)
KATHMANDU_OFFSET = timedelta(hours=5, minutes=45)


def t(text):
    return time.fromisoformat(text)


def test_the_test_date_really_is_a_monday():
    assert MONDAY.weekday() == 0


def test_slots_of_one_block_are_aware_kathmandu_datetimes():
    schedule = WeeklyScheduleFactory(start_time=t("09:00"), end_time=t("12:00"), slot_minutes=30)

    slots = slots_for(schedule.doctor, MONDAY)

    assert [slot.strftime("%H:%M") for slot in slots] == [
        "09:00", "09:30", "10:00", "10:30", "11:00", "11:30",
    ]  # fmt: skip
    for slot in slots:
        assert slot.tzinfo is KATHMANDU
        assert slot.utcoffset() == KATHMANDU_OFFSET
        assert slot.date() == MONDAY


def test_a_09_00_kathmandu_slot_is_03_15_utc():
    schedule = WeeklyScheduleFactory(start_time=t("09:00"), end_time=t("10:00"))

    first = slots_for(schedule.doctor, MONDAY)[0]

    assert first.astimezone(UTC).time() == t("03:15")


@pytest.mark.parametrize(("minutes", "count"), [(10, 6), (15, 4), (20, 3), (30, 2)])
def test_slot_length_decides_how_many_slots_fit_in_one_hour(minutes, count):
    schedule = WeeklyScheduleFactory(
        start_time=t("09:00"), end_time=t("10:00"), slot_minutes=minutes
    )

    slots = slots_for(schedule.doctor, MONDAY)

    assert len(slots) == count
    assert slots[-1] + timedelta(minutes=minutes) == slots[0].replace(hour=10)


def test_two_blocks_in_one_day_leave_the_lunch_break_empty():
    first = WeeklyScheduleFactory(start_time=t("09:00"), end_time=t("12:00"))
    WeeklyScheduleFactory(doctor=first.doctor, start_time=t("14:00"), end_time=t("17:00"))

    slots = slots_for(first.doctor, MONDAY)

    assert len(slots) == 12
    assert not [s for s in slots if time(12, 0) <= s.time() < time(14, 0)]


def test_slots_are_sorted_even_if_the_afternoon_block_was_created_first():
    afternoon = WeeklyScheduleFactory(start_time=t("14:00"), end_time=t("15:00"))
    WeeklyScheduleFactory(doctor=afternoon.doctor, start_time=t("09:00"), end_time=t("10:00"))

    slots = slots_for(afternoon.doctor, MONDAY)

    assert slots == sorted(slots)
    assert slots[0].time() == t("09:00")
    assert slots[-1].time() == t("14:30")


def test_a_day_without_a_block_has_no_slots():
    schedule = WeeklyScheduleFactory()  # Monday

    assert slots_for(schedule.doctor, MONDAY + timedelta(days=1)) == []


def test_blocks_of_another_doctor_are_ignored():
    WeeklyScheduleFactory()

    assert slots_for(DoctorFactory(), MONDAY) == []


@pytest.mark.parametrize(
    ("day", "has_slots"),
    [
        pytest.param(date(2027, 1, 4), True, id="monday-before-time-off"),
        pytest.param(date(2027, 1, 11), False, id="first-day-of-time-off"),
        pytest.param(date(2027, 1, 18), False, id="last-day-of-time-off"),
        pytest.param(date(2027, 1, 25), True, id="monday-after-time-off"),
    ],
)
def test_time_off_includes_its_first_and_last_day(day, has_slots):
    schedule = WeeklyScheduleFactory()  # Monday
    TimeOffFactory(doctor=schedule.doctor, start_date=date(2027, 1, 11), end_date=date(2027, 1, 18))

    assert bool(slots_for(schedule.doctor, day)) is has_slots


def test_time_off_of_another_doctor_does_not_matter():
    schedule = WeeklyScheduleFactory()
    TimeOffFactory(start_date=MONDAY, end_date=MONDAY)  # another doctor

    assert slots_for(schedule.doctor, MONDAY) != []


def test_slots_for_runs_at_most_2_queries_for_many_blocks(django_assert_max_num_queries):
    first = WeeklyScheduleFactory(start_time=t("08:00"), end_time=t("10:00"))
    WeeklyScheduleFactory(doctor=first.doctor, start_time=t("10:00"), end_time=t("12:00"))
    WeeklyScheduleFactory(doctor=first.doctor, start_time=t("14:00"), end_time=t("16:00"))
    WeeklyScheduleFactory(doctor=first.doctor, start_time=t("16:00"), end_time=t("18:00"))

    with django_assert_max_num_queries(2):
        slots = slots_for(first.doctor, MONDAY)

    assert len(slots) == 16


def test_slots_for_runs_at_most_2_queries_on_a_day_off(django_assert_max_num_queries):
    schedule = WeeklyScheduleFactory()
    TimeOffFactory(doctor=schedule.doctor, start_date=MONDAY, end_date=MONDAY)

    with django_assert_max_num_queries(2):
        assert slots_for(schedule.doctor, MONDAY) == []
