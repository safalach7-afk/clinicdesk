"""Reports: clinic questions answered inside the database, in ONE query each.

No function loops over rows in Python to compute totals. Sums, counts and
percentages are all calculated by PostgreSQL.
"""

import calendar
from datetime import date, datetime, time, timedelta

from django.db.models import (
    Case,
    Count,
    DecimalField,
    F,
    IntegerField,
    Max,
    OuterRef,
    Q,
    Subquery,
    Sum,
    When,
)
from django.db.models.functions import (
    Cast,
    Coalesce,
    Extract,
    ExtractHour,
    ExtractMinute,
    ExtractMonth,
    Round,
)
from django.utils import timezone

from .models import Appointment, Doctor, Patient, WeeklySchedule
from .timezones import KATHMANDU

Status = Appointment.Status


def local_midnight(day):
    """00:00 of a calendar day in Kathmandu, as an aware datetime."""
    return datetime.combine(day, time.min, tzinfo=KATHMANDU)


def month_range(year, month):
    """[first moment of the month, first moment of the next month) in Kathmandu time."""
    first = date(year, month, 1)
    after = date(year + month // 12, month % 12 + 1, 1)
    return local_midnight(first), local_midnight(after)


def months_before(day, months):
    """The same day-of-month `months` months earlier (31 March - 1 month = 28 February)."""
    year, month_index = divmod(day.year * 12 + day.month - 1 - months, 12)
    month = month_index + 1
    last_day = calendar.monthrange(year, month)[1]
    return day.replace(year=year, month=month, day=min(day.day, last_day))


def percent(part, whole):
    """part * 100 / whole, rounded to one decimal. Calculated by the database."""
    return Round(
        Cast(part, DecimalField(max_digits=12, decimal_places=4)) * 100 / whole, precision=1
    )


def minutes_of_day(field):
    """A TimeField as minutes since midnight, calculated in SQL."""
    return ExtractHour(field) * 60 + ExtractMinute(field)


def doctor_utilisation(week_start):
    """Every active doctor with scheduled minutes, booked minutes and the percentage.

    The week is the 7 Kathmandu days starting at `week_start`. Each weekday occurs once
    in 7 days, so scheduled minutes are simply the sum of the doctor's weekly blocks.
    Booked minutes are the lengths of active (not cancelled) appointments that START
    in the week. A doctor without a schedule has scheduled_minutes = None and
    utilisation_percent = None.

    Known limit: time off is ignored. A doctor on leave still shows all scheduled minutes.

    Each total is its own Subquery. Joining schedules and appointments in one query would
    multiply the rows (3 blocks x 5 appointments = 15 rows) and inflate every total.
    """
    week_from = local_midnight(week_start)
    week_to = local_midnight(week_start + timedelta(days=7))

    scheduled = (
        WeeklySchedule.objects.filter(doctor=OuterRef("pk"))
        .order_by()
        .values("doctor")
        .annotate(total=Sum(minutes_of_day("end_time") - minutes_of_day("start_time")))
        .values("total")
    )
    booked = (
        Appointment.objects.active()
        .filter(doctor=OuterRef("pk"), start__gte=week_from, start__lt=week_to)
        .order_by()
        .values("doctor")
        .annotate(total=Sum(Cast(Extract(F("end") - F("start"), "epoch"), IntegerField()) / 60))
        .values("total")
    )
    return (
        Doctor.objects.filter(is_active=True)
        .select_related("user")
        .annotate(
            scheduled_minutes=Subquery(scheduled, output_field=IntegerField()),
            booked_minutes=Coalesce(Subquery(booked, output_field=IntegerField()), 0),
        )
        .annotate(
            utilisation_percent=Case(
                When(
                    scheduled_minutes__gt=0,
                    then=percent(F("booked_minutes"), F("scheduled_minutes")),
                ),
                default=None,
                output_field=DecimalField(max_digits=6, decimal_places=1),
            )
        )
        .order_by("pk")
    )


def patients_with_next_appointment(now=None):
    """Every patient with the start and the doctor's name of their next active appointment.

    Patients without one get None in both fields.
    """
    now = now or timezone.now()
    upcoming = Appointment.objects.upcoming(now).filter(patient=OuterRef("pk"))
    return Patient.objects.annotate(
        next_start=Subquery(upcoming.values("start")[:1]),
        next_doctor_name=Subquery(upcoming.values("doctor__user__full_name")[:1]),
    )


def no_show_rate_by_department(year, month):
    """Per department: appointments, no-shows and the no-show rate in percent (one decimal).

    A cancelled appointment cannot be a no-show, so cancelled ones are left out of both
    counts. The month is a Kathmandu month. Departments without appointments are not listed.
    """
    first, after = month_range(year, month)
    return (
        Appointment.objects.active()
        .filter(start__gte=first, start__lt=after)
        .values(department=F("doctor__department__name"))
        .annotate(
            total=Count("pk"),
            no_shows=Count("pk", filter=Q(status=Status.NO_SHOW)),
        )
        .annotate(rate_percent=percent(F("no_shows"), F("total")))
        .order_by("department")
    )


def revenue_by_month(year):
    """Per department and month: the sum of fee_at_booking of completed appointments.

    Months follow Kathmandu time. An appointment at 00:30 on 1 February in Kathmandu is
    still 31 January in UTC, and it belongs to February. Months without revenue are not listed.
    """
    first, _ = month_range(year, 1)
    after, _ = month_range(year + 1, 1)
    return (
        Appointment.objects.filter(status=Status.COMPLETED, start__gte=first, start__lt=after)
        .annotate(month=ExtractMonth("start", tzinfo=KATHMANDU))
        .values("month", department=F("doctor__department__name"))
        .annotate(revenue=Sum("fee_at_booking"))
        .order_by("department", "month")
    )


def repeat_no_show_patients(min_count=3, months=6, now=None):
    """Patients with at least `min_count` no-shows in the last `months` months.

    Adds recent_no_shows and last_visit (the start of their latest COMPLETED appointment,
    None if they never came). The window starts at Kathmandu midnight, `months` months
    before today. Both numbers come from one join, so they cannot multiply each other.
    """
    now = now or timezone.now()
    today = now.astimezone(KATHMANDU).date()
    since = local_midnight(months_before(today, months))
    missed = Q(
        appointments__status=Status.NO_SHOW,
        appointments__start__gte=since,
        appointments__start__lte=now,
    )
    return (
        Patient.objects.annotate(
            recent_no_shows=Count("appointments", filter=missed),
            last_visit=Max("appointments__start", filter=Q(appointments__status=Status.COMPLETED)),
        )
        .filter(recent_no_shows__gte=min_count)
        .order_by("-recent_no_shows", "full_name")
    )
