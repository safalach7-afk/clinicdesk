from datetime import date, datetime, time, timedelta
from decimal import Decimal

import pytest
from django.db import connection

from accounts.tests.factories import UserFactory
from clinic.reports import (
    doctor_utilisation,
    months_before,
    no_show_rate_by_department,
    patients_with_next_appointment,
    repeat_no_show_patients,
    revenue_by_month,
)
from clinic.tests.factories import (
    AppointmentFactory,
    DepartmentFactory,
    DoctorFactory,
    PatientFactory,
    WeeklyScheduleFactory,
)
from clinic.timezones import KATHMANDU

pytestmark = pytest.mark.django_db

MONDAY = date(2027, 1, 4)
TUESDAY = MONDAY + timedelta(days=1)
NEXT_MONDAY = MONDAY + timedelta(days=7)


def at(day, text):
    return datetime.combine(day, time.fromisoformat(text), tzinfo=KATHMANDU)


def book(doctor, start, minutes=30, status="booked", **kwargs):
    return AppointmentFactory(
        doctor=doctor,
        start=start,
        end=start + timedelta(minutes=minutes),
        status=status,
        **kwargs,
    )


def schedule(doctor, weekday, start, end):
    return WeeklyScheduleFactory(
        doctor=doctor,
        weekday=weekday,
        start_time=time.fromisoformat(start),
        end_time=time.fromisoformat(end),
    )


# ---------- helpers ----------


@pytest.mark.parametrize(
    ("day", "months", "expected"),
    [
        (date(2027, 1, 15), 6, date(2026, 7, 15)),
        (date(2027, 3, 31), 1, date(2027, 2, 28)),
        (date(2024, 3, 31), 1, date(2024, 2, 29)),
        (date(2027, 1, 31), 12, date(2026, 1, 31)),
    ],
)
def test_months_before(day, months, expected):
    assert months_before(day, months) == expected


# ---------- 1. doctor_utilisation ----------


def test_doctor_utilisation_on_hand_counted_data(django_assert_num_queries):
    doctor = DoctorFactory()
    schedule(doctor, 0, "09:00", "12:00")  # Monday 180
    schedule(doctor, 0, "14:00", "16:00")  # Monday 120
    schedule(doctor, 1, "09:00", "12:00")  # Tuesday 180  -> 480 in total
    book(doctor, at(MONDAY, "09:00"), 30)
    book(doctor, at(MONDAY, "10:00"), 45, status="confirmed")
    book(doctor, at(TUESDAY, "09:00"), 60, status="completed")
    book(doctor, at(TUESDAY, "11:00"), 30, status="cancelled")  # ignored
    book(doctor, at(NEXT_MONDAY, "09:00"), 30)  # another week, ignored

    with django_assert_num_queries(1):
        rows = {row.pk: row for row in doctor_utilisation(MONDAY)}
        assert rows[doctor.pk].user.email  # select_related: no extra query

    row = rows[doctor.pk]
    assert row.scheduled_minutes == 480
    assert row.booked_minutes == 135  # 30 + 45 + 60
    assert row.utilisation_percent == Decimal("28.1")  # 135 * 100 / 480 = 28.125


def test_a_doctor_without_a_schedule_shows_none_and_not_an_error():
    doctor = DoctorFactory()
    book(doctor, at(MONDAY, "09:00"), 30)

    row = {r.pk: r for r in doctor_utilisation(MONDAY)}[doctor.pk]

    assert row.scheduled_minutes is None
    assert row.utilisation_percent is None
    assert row.booked_minutes == 30


def test_a_doctor_with_a_schedule_and_no_appointments_is_at_zero_percent():
    doctor = DoctorFactory()
    schedule(doctor, 0, "09:00", "10:00")

    row = {r.pk: r for r in doctor_utilisation(MONDAY)}[doctor.pk]

    assert row.scheduled_minutes == 60
    assert row.booked_minutes == 0
    assert row.utilisation_percent == Decimal("0")


def test_inactive_doctors_are_left_out():
    inactive = DoctorFactory(is_active=False)
    schedule(inactive, 0, "09:00", "10:00")

    assert inactive.pk not in {row.pk for row in doctor_utilisation(MONDAY)}


def test_many_schedule_blocks_and_many_appointments_do_not_multiply_the_totals():
    doctor = DoctorFactory()
    for start, end in [
        ("08:00", "09:00"),
        ("09:00", "10:00"),
        ("10:00", "11:00"),
        ("11:00", "12:00"),
    ]:
        schedule(doctor, 0, start, end)  # 4 blocks x 60 = 240
    for start in ["08:00", "08:30", "09:00", "09:30", "10:00"]:
        book(doctor, at(MONDAY, start), 30)  # 5 x 30 = 150

    row = {r.pk: r for r in doctor_utilisation(MONDAY)}[doctor.pk]

    # A plain join would give 4 x 5 = 20 rows and booked = 600.
    assert row.scheduled_minutes == 240
    assert row.booked_minutes == 150
    assert row.utilisation_percent == Decimal("62.5")


def test_the_week_follows_kathmandu_midnight():
    doctor = DoctorFactory()
    schedule(doctor, 0, "09:00", "10:00")
    book(doctor, at(date(2027, 1, 3), "23:30"), 30)  # Sunday before: ends at midnight, out
    book(doctor, at(MONDAY, "00:10"), 30)  # first minutes of the week: in
    book(doctor, at(date(2027, 1, 10), "23:00"), 30)  # last evening of the week: in
    book(doctor, at(NEXT_MONDAY, "00:00"), 30)  # next week: out

    row = {r.pk: r for r in doctor_utilisation(MONDAY)}[doctor.pk]

    assert row.booked_minutes == 60
    assert row.utilisation_percent == Decimal("100")


# ---------- 2. patients_with_next_appointment ----------


def test_patients_with_next_appointment(django_assert_num_queries):
    now = at(MONDAY, "12:00")
    ram = DoctorFactory(user=UserFactory(full_name="Ram Thapa"))
    sita = DoctorFactory(user=UserFactory(full_name="Sita Rai"))

    busy = PatientFactory(full_name="Has Next")
    book(ram, at(MONDAY, "08:00"), patient=busy, status="completed")  # past
    book(ram, at(MONDAY, "12:30"), patient=busy, status="cancelled")  # cancelled
    book(sita, at(MONDAY, "15:00"), patient=busy, status="confirmed")  # later
    book(ram, at(MONDAY, "13:00"), patient=busy)  # the next one

    past_only = PatientFactory(full_name="Past Only")
    book(ram, at(MONDAY, "09:00"), patient=past_only, status="completed")
    PatientFactory(full_name="Never Booked")

    with django_assert_num_queries(1):
        rows = {
            p.full_name: (p.next_start, p.next_doctor_name)
            for p in patients_with_next_appointment(now)
        }

    assert rows["Has Next"] == (at(MONDAY, "13:00"), "Ram Thapa")
    assert rows["Past Only"] == (None, None)
    assert rows["Never Booked"] == (None, None)


# ---------- 3. no_show_rate_by_department ----------


def test_no_show_rate_by_department_on_hand_counted_data(django_assert_num_queries):
    cardio = DoctorFactory(department=DepartmentFactory(name="Cardiology", slug="cardiology"))
    neuro = DoctorFactory(department=DepartmentFactory(name="Neurology", slug="neurology"))
    for hour, status in [("09:00", "completed"), ("10:00", "completed"), ("11:00", "completed")]:
        book(cardio, at(date(2027, 1, 5), hour), status=status)
    book(cardio, at(date(2027, 1, 5), "12:00"), status="no_show")
    book(cardio, at(date(2027, 1, 5), "13:00"), status="cancelled")  # left out
    book(cardio, at(date(2027, 2, 2), "09:00"), status="no_show")  # another month
    book(neuro, at(date(2027, 1, 6), "09:00"), status="no_show")
    book(neuro, at(date(2027, 1, 6), "10:00"), status="completed")
    book(neuro, at(date(2027, 1, 6), "11:00"), status="booked")

    with django_assert_num_queries(1):
        rows = list(no_show_rate_by_department(2027, 1))

    assert rows == [
        {"department": "Cardiology", "total": 4, "no_shows": 1, "rate_percent": Decimal("25.0")},
        {"department": "Neurology", "total": 3, "no_shows": 1, "rate_percent": Decimal("33.3")},
    ]


def test_no_show_month_follows_kathmandu_time():
    doctor = DoctorFactory(department=DepartmentFactory(name="Cardiology", slug="cardiology"))
    # 00:30 on 1 January in Kathmandu is still 31 December in UTC.
    book(doctor, at(date(2027, 1, 1), "00:30"), status="no_show")
    book(doctor, at(date(2027, 1, 15), "09:00"), status="completed")
    book(doctor, at(date(2027, 2, 1), "00:30"), status="completed")  # February in Kathmandu

    rows = list(no_show_rate_by_department(2027, 1))

    assert rows == [
        {"department": "Cardiology", "total": 2, "no_shows": 1, "rate_percent": Decimal("50.0")}
    ]


def test_december_is_handled_and_an_empty_month_gives_nothing():
    doctor = DoctorFactory()
    book(doctor, at(date(2026, 12, 31), "23:30"), status="no_show")

    assert len(list(no_show_rate_by_department(2026, 12))) == 1
    assert list(no_show_rate_by_department(2027, 1)) == []


# ---------- 4. revenue_by_month ----------


def test_revenue_by_month_on_hand_counted_data(django_assert_num_queries):
    cardio = DoctorFactory(department=DepartmentFactory(name="Cardiology", slug="cardiology"))
    neuro = DoctorFactory(department=DepartmentFactory(name="Neurology", slug="neurology"))
    book(cardio, at(date(2027, 1, 5), "09:00"), status="completed", fee_at_booking=Decimal("500"))
    book(cardio, at(date(2027, 1, 20), "09:00"), status="completed", fee_at_booking=Decimal("700"))
    book(cardio, at(date(2027, 1, 21), "09:00"), status="booked", fee_at_booking=Decimal("999"))
    book(cardio, at(date(2027, 1, 22), "09:00"), status="no_show", fee_at_booking=Decimal("999"))
    # 00:30 on 1 February in Kathmandu is 31 January in UTC. It is a February sale.
    book(cardio, at(date(2027, 2, 1), "00:30"), status="completed", fee_at_booking=Decimal("300"))
    book(neuro, at(date(2027, 1, 6), "09:00"), status="completed", fee_at_booking=Decimal("1000"))

    with django_assert_num_queries(1):
        rows = list(revenue_by_month(2027))

    assert rows == [
        {"month": 1, "department": "Cardiology", "revenue": Decimal("1200")},
        {"month": 2, "department": "Cardiology", "revenue": Decimal("300")},
        {"month": 1, "department": "Neurology", "revenue": Decimal("1000")},
    ]


def test_the_year_also_follows_kathmandu_time():
    doctor = DoctorFactory(department=DepartmentFactory(name="Cardiology", slug="cardiology"))
    # 00:30 on 1 January 2027 in Kathmandu is 31 December 2026 in UTC.
    book(doctor, at(date(2027, 1, 1), "00:30"), status="completed", fee_at_booking=Decimal("400"))

    assert list(revenue_by_month(2026)) == []
    assert list(revenue_by_month(2027)) == [
        {"month": 1, "department": "Cardiology", "revenue": Decimal("400")}
    ]


# ---------- 5. repeat_no_show_patients ----------


def build_repeat_no_show_data():
    doctor = DoctorFactory()
    patients = {name: PatientFactory(full_name=name) for name in "ABCD"}

    def missed(name, day):
        book(doctor, at(day, "09:00"), patient=patients[name], status="no_show")

    # A: three in the window, one too old, and a completed visit
    for day in [date(2026, 12, 10), date(2026, 11, 10), date(2026, 10, 10), date(2026, 6, 10)]:
        missed("A", day)
    book(doctor, at(date(2026, 9, 1), "10:00"), patient=patients["A"], status="completed")
    # B: only two
    for day in [date(2026, 12, 11), date(2026, 11, 11)]:
        missed("B", day)
    # C: two, and a third one day too early (the window starts on 15 July)
    for day in [date(2026, 12, 12), date(2026, 11, 12), date(2026, 7, 14)]:
        missed("C", day)
    # D: two, and a third exactly on the first day of the window
    for day in [date(2026, 12, 13), date(2026, 11, 13), date(2026, 7, 15)]:
        missed("D", day)
    return patients


def test_repeat_no_show_patients(django_assert_num_queries):
    build_repeat_no_show_data()
    now = at(date(2027, 1, 15), "12:00")

    with django_assert_num_queries(1):
        rows = list(repeat_no_show_patients(now=now))

    assert [(p.full_name, p.recent_no_shows) for p in rows] == [("A", 3), ("D", 3)]
    assert rows[0].last_visit == at(date(2026, 9, 1), "10:00")
    assert rows[1].last_visit is None  # D never came


def test_repeat_no_show_patients_with_a_lower_minimum():
    build_repeat_no_show_data()
    now = at(date(2027, 1, 15), "12:00")

    names = [p.full_name for p in repeat_no_show_patients(min_count=2, now=now)]

    assert names == ["A", "D", "B", "C"]  # most no-shows first, then by name


# ---------- 6. the index ----------


def test_the_partial_index_for_next_appointments_exists():
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT indexdef FROM pg_indexes WHERE indexname = 'clinic_appt_pat_active_idx'"
        )
        row = cursor.fetchone()

    assert row is not None
    assert "WHERE" in row[0]
