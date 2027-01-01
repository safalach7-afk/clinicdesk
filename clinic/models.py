from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.conf import settings
from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import RangeBoundary, RangeOperators
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower
from django.utils import timezone

from .ranges import TsTzRange
from .record_numbers import format_record_number, next_record_number
from .timezones import KATHMANDU
from .validators import normalise_phone

MAX_AGE_YEARS = 120
OPEN_TIME = time(6, 0)
CLOSE_TIME = time(21, 0)


def minutes_of(value):
    """A time of day as minutes since midnight."""
    return value.hour * 60 + value.minute


def years_ago(today, years):
    """The same day `years` years ago (29 February becomes 28 February)."""
    try:
        return today.replace(year=today.year - years)
    except ValueError:
        return today.replace(year=today.year - years, day=28)


class Department(models.Model):
    name = models.CharField(max_length=100)
    slug = models.SlugField(unique=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(Lower("name"), name="clinic_department_name_ci_unique"),
        ]

    def __str__(self):
        return self.name


class Doctor(models.Model):
    # PROTECT: deleting a login or a department must never delete a doctor
    # (and, later, the appointments that point to the doctor).
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="doctor_profile",
    )
    department = models.ForeignKey(
        Department,
        on_delete=models.PROTECT,
        related_name="doctors",
    )
    nmc_number = models.CharField(
        "NMC registration number",
        max_length=20,
        unique=True,
        # \A and \Z: unlike ^ and $, they do not accept a trailing newline.
        validators=[RegexValidator(r"\A[0-9]+\Z", "Use digits only.")],
    )
    consultation_fee = models.DecimalField(
        max_digits=7,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("10000"))],
    )
    bio = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(consultation_fee__gte=0) & Q(consultation_fee__lte=10000),
                name="clinic_doctor_fee_between_0_and_10000",
            ),
            models.CheckConstraint(
                condition=Q(nmc_number__regex=r"^[0-9]+$"),
                name="clinic_doctor_nmc_digits_only",
            ),
        ]

    def __str__(self):
        return f"Dr. {self.user.full_name or self.user.email}"


class Patient(models.Model):
    class Sex(models.TextChoices):
        MALE = "M", "Male"
        FEMALE = "F", "Female"
        OTHER = "O", "Other"

    # SET_NULL: reception registers people without a login, and deleting a login
    # must never delete the patient's record.
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="patient_profile",
    )
    full_name = models.CharField(max_length=150)
    phone = models.CharField(max_length=10)
    date_of_birth = models.DateField()
    sex = models.CharField(max_length=1, choices=Sex.choices)
    record_number = models.PositiveBigIntegerField(
        unique=True,
        editable=False,
        default=next_record_number,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["full_name"]
        constraints = [
            models.UniqueConstraint(
                Lower("full_name"),
                "phone",
                "date_of_birth",
                name="clinic_patient_identity_unique",
            ),
            models.CheckConstraint(
                condition=Q(phone__regex=r"^9[78][0-9]{8}$"),
                name="clinic_patient_phone_format",
            ),
        ]

    def __str__(self):
        return self.full_name

    def clean_fields(self, exclude=None):
        """Normalise the phone first, so "+977 984-1234567" is not rejected as too long."""
        errors = {}
        if exclude is None or "phone" not in exclude:
            try:
                self.phone = normalise_phone(self.phone)
            except ValidationError as exc:
                errors["phone"] = exc.error_list
        try:
            super().clean_fields(exclude=exclude)
        except ValidationError as exc:
            errors = exc.update_error_dict(errors)
        if errors:
            raise ValidationError(errors)

    def clean(self):
        super().clean()
        if not isinstance(self.date_of_birth, date):
            return  # clean_fields already reported the problem
        today = timezone.localdate()
        if self.date_of_birth > today:
            raise ValidationError({"date_of_birth": "Date of birth cannot be in the future."})
        if self.date_of_birth < years_ago(today, MAX_AGE_YEARS):
            raise ValidationError(
                {"date_of_birth": f"Date of birth cannot be more than {MAX_AGE_YEARS} years ago."}
            )

    @property
    def record_code(self):
        """The number as people see it, for example CD-000123."""
        return format_record_number(self.record_number)


class WeeklySchedule(models.Model):
    """One block of working hours of a doctor on one weekday."""

    class Weekday(models.IntegerChoices):
        MONDAY = 0, "Monday"  # Python numbering: date.weekday()
        TUESDAY = 1, "Tuesday"
        WEDNESDAY = 2, "Wednesday"
        THURSDAY = 3, "Thursday"
        FRIDAY = 4, "Friday"
        SATURDAY = 5, "Saturday"
        SUNDAY = 6, "Sunday"

    class SlotLength(models.IntegerChoices):
        TEN = 10, "10 minutes"
        FIFTEEN = 15, "15 minutes"
        TWENTY = 20, "20 minutes"
        THIRTY = 30, "30 minutes"

    # CASCADE: a schedule is only configuration, it has no value without its doctor.
    doctor = models.ForeignKey(
        Doctor,
        on_delete=models.CASCADE,
        related_name="weekly_schedules",
    )
    weekday = models.PositiveSmallIntegerField(choices=Weekday.choices)
    start_time = models.TimeField()
    end_time = models.TimeField()
    slot_minutes = models.PositiveSmallIntegerField(choices=SlotLength.choices)

    class Meta:
        ordering = ["doctor", "weekday", "start_time"]
        constraints = [
            models.CheckConstraint(
                condition=Q(end_time__gt=models.F("start_time")),
                name="clinic_schedule_end_after_start",
            ),
            models.CheckConstraint(
                condition=Q(slot_minutes__in=[10, 15, 20, 30]),
                name="clinic_schedule_slot_length_allowed",
            ),
            models.CheckConstraint(
                condition=Q(start_time__gte=OPEN_TIME) & Q(end_time__lte=CLOSE_TIME),
                name="clinic_schedule_hours_06_to_21",
            ),
            models.CheckConstraint(
                condition=Q(weekday__gte=0) & Q(weekday__lte=6),
                name="clinic_schedule_weekday_0_to_6",
            ),
        ]

    def __str__(self):
        return (
            f"{self.doctor} {self.get_weekday_display()} "
            f"{self.start_time:%H:%M}-{self.end_time:%H:%M}"
        )

    def clean(self):
        super().clean()
        start, end = self.start_time, self.end_time
        if not (isinstance(start, time) and isinstance(end, time)):
            return
        if end <= start:
            return
        errors = {}
        if self.doctor_id is not None and isinstance(self.weekday, int):
            overlapping = WeeklySchedule.objects.filter(
                doctor_id=self.doctor_id,
                weekday=self.weekday,
                start_time__lt=end,
                end_time__gt=start,
            )
            if self.pk:
                overlapping = overlapping.exclude(pk=self.pk)
            if overlapping.exists():
                errors.setdefault("__all__", []).append(
                    ValidationError("This block overlaps another block of the same doctor.")
                )
        if isinstance(self.slot_minutes, int) and self.slot_minutes > 0:
            length = minutes_of(end) - minutes_of(start)
            if length % self.slot_minutes != 0:
                errors.setdefault("end_time", []).append(
                    ValidationError(
                        f"The block must be a whole number of {self.slot_minutes}-minute slots."
                    )
                )
        if errors:
            raise ValidationError(errors)


class TimeOff(models.Model):
    """A range of whole days (both ends included) when a doctor does not work."""

    # CASCADE: time off is configuration too.
    doctor = models.ForeignKey(Doctor, on_delete=models.CASCADE, related_name="time_off")
    start_date = models.DateField()
    end_date = models.DateField()
    reason = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["doctor", "start_date"]
        verbose_name_plural = "time off"
        constraints = [
            models.CheckConstraint(
                condition=Q(end_date__gte=models.F("start_date")),
                name="clinic_timeoff_end_not_before_start",
            ),
        ]

    def __str__(self):
        return f"{self.doctor} off {self.start_date} to {self.end_date}"


class AppointmentQuerySet(models.QuerySet):
    def active(self):
        """Everything except cancelled appointments (they do not block the time)."""
        return self.exclude(status=Appointment.Status.CANCELLED)

    def upcoming(self, now):
        """Active appointments that start at `now` or later, earliest first."""
        return self.active().filter(start__gte=now).order_by("start")

    def overlapping(self, start, end):
        """Appointments that overlap [start, end). Touching ends do not overlap."""
        return self.filter(start__lt=end, end__gt=start)

    def for_local_day(self, local_date):
        """Appointments starting on one Kathmandu calendar day.
        Two aware boundaries instead of `start__date`, so PostgreSQL can use the index on `start`.
        """
        day_start = datetime.combine(local_date, time.min, tzinfo=KATHMANDU)
        next_day_start = datetime.combine(
            local_date + timedelta(days=1), time.min, tzinfo=KATHMANDU
        )
        return self.filter(start__gte=day_start, start__lt=next_day_start)


class Appointment(models.Model):
    class Status(models.TextChoices):
        BOOKED = "booked", "Booked"
        CONFIRMED = "confirmed", "Confirmed"
        CHECKED_IN = "checked_in", "Checked in"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"
        NO_SHOW = "no_show", "No show"

    # PROTECT everywhere: an appointment is medical history and must never
    # disappear because a patient, doctor or user was deleted.
    patient = models.ForeignKey(Patient, on_delete=models.PROTECT, related_name="appointments")
    doctor = models.ForeignKey(Doctor, on_delete=models.PROTECT, related_name="appointments")
    start = models.DateTimeField()
    end = models.DateTimeField()
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.BOOKED)
    fee_at_booking = models.DecimalField(max_digits=7, decimal_places=2, editable=False, blank=True)
    reason = models.CharField(max_length=255, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="appointments_created",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = AppointmentQuerySet.as_manager()

    class Meta:
        ordering = ["start"]
        indexes = [
            models.Index(fields=["doctor", "start"], name="clinic_appt_doctor_start_idx"),
            models.Index(fields=["patient", "start"], name="clinic_appt_patient_start_idx"),
            models.Index(
                fields=["patient", "start"],
                condition=~Q(status="cancelled"),
                name="clinic_appt_pat_active_idx",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(end__gt=models.F("start")),
                name="clinic_appt_end_after_start",
            ),
            # Same doctor + overlapping time range = refused. RangeBoundary() means
            # [start, end): the start is inside, the end is outside, so
            # 09:00-09:15 and 09:15-09:30 do not clash.
            ExclusionConstraint(
                name="clinic_appt_doctor_no_overlap",
                expressions=[
                    ("doctor", RangeOperators.EQUAL),
                    (TsTzRange("start", "end", RangeBoundary()), RangeOperators.OVERLAPS),
                ],
                condition=~Q(status="cancelled"),
            ),
            ExclusionConstraint(
                name="clinic_appt_patient_no_overlap",
                expressions=[
                    ("patient", RangeOperators.EQUAL),
                    (TsTzRange("start", "end", RangeBoundary()), RangeOperators.OVERLAPS),
                ],
                condition=~Q(status="cancelled"),
            ),
            models.CheckConstraint(
                condition=Q(fee_at_booking__gte=0),
                name="clinic_appt_fee_not_negative",
            ),
        ]

    def __str__(self):
        return (
            f"{self.patient} with {self.doctor} at {timezone.localtime(self.start):%Y-%m-%d %H:%M}"
        )

    def save(self, *args, **kwargs):
        if self._state.adding and self.fee_at_booking is None:
            self.fee_at_booking = self.doctor.consultation_fee
        super().save(*args, **kwargs)

    def clean(self):
        super().clean()
        if self.start and self.end and self.end <= self.start:
            raise ValidationError({"end": "The end must be after the start."})
