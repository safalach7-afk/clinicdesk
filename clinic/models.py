from datetime import date
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower
from django.utils import timezone

from .validators import normalise_phone

MAX_AGE_YEARS = 120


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
