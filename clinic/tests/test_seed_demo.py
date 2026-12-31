from datetime import datetime, time
from io import StringIO
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.db.models import F
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from clinic.management.commands.seed_demo import DEMO_DOMAIN, DEMO_PASSWORD, clear_demo_data
from clinic.models import Appointment, Department, Doctor, Patient, TimeOff, WeeklySchedule
from clinic.timezones import KATHMANDU

pytestmark = pytest.mark.django_db

SMALL = {"doctors": 3, "patients": 60, "days": 6}
User = get_user_model()


@pytest.fixture(autouse=True)
def debug_on(settings):
    settings.DEBUG = True  # the test settings have DEBUG = False


def seed(**options):
    call_command("seed_demo", stdout=StringIO(), **{**SMALL, **options})


def counts():
    result = {
        model.__name__: model.objects.count()
        for model in (Department, Doctor, Patient, WeeklySchedule, TimeOff, Appointment)
    }
    result["DemoUsers"] = User.objects.filter(email__endswith=f"@{DEMO_DOMAIN}").count()
    return result


def snapshot():
    """Everything except record numbers (they keep growing) and timestamps."""
    patients = list(
        Patient.objects.order_by("phone").values_list(
            "full_name", "phone", "date_of_birth", "sex", "user__email"
        )
    )
    appointments = list(
        Appointment.objects.order_by("doctor__nmc_number", "start").values_list(
            "doctor__nmc_number", "patient__phone", "start", "end", "status", "fee_at_booking"
        )
    )
    return patients, appointments


def test_it_creates_data_in_every_table():
    seed()

    result = counts()
    assert result["Patient"] == 60
    assert result["Doctor"] == 3
    assert result["Department"] > 0
    assert result["WeeklySchedule"] > 0
    assert result["TimeOff"] > 0
    assert result["Appointment"] > 0
    assert result["DemoUsers"] > 3


def test_most_patients_have_no_login_and_record_numbers_are_unique():
    seed()

    with_login = Patient.objects.filter(user__isnull=False).count()
    assert 0 < with_login < 30
    assert Patient.objects.values("record_number").distinct().count() == 60


def test_demo_users_share_one_password_hash_that_works():
    seed()

    users = User.objects.filter(email__endswith=f"@{DEMO_DOMAIN}")
    assert users.values("password").distinct().count() == 1
    assert users.first().check_password(DEMO_PASSWORD)


def test_statuses_follow_the_day_and_the_fee_is_the_doctors_fee():
    seed()
    midnight = datetime.combine(timezone.localdate(), time.min, tzinfo=KATHMANDU)
    past = Appointment.objects.filter(start__lt=midnight)
    future = Appointment.objects.filter(start__gte=midnight)

    assert past.exists()
    assert future.exists()
    assert set(past.values_list("status", flat=True)) <= {"completed", "no_show", "cancelled"}
    assert set(future.values_list("status", flat=True)) <= {"booked", "confirmed"}
    assert not Appointment.objects.exclude(fee_at_booking=F("doctor__consultation_fee")).exists()


def test_the_same_seed_gives_the_same_data():
    seed(seed=7)
    first = snapshot()

    seed(seed=7, clear=True)

    assert snapshot() == first


def test_another_seed_gives_other_data():
    seed(seed=7)
    first = snapshot()

    seed(seed=8, clear=True)

    assert snapshot() != first


def test_clear_then_seeding_gives_the_same_counts():
    seed()
    first = counts()

    seed(clear=True)

    assert counts() == first


def test_it_refuses_when_debug_is_off(settings):
    settings.DEBUG = False

    with pytest.raises(CommandError, match="DEBUG"):
        seed()

    assert Doctor.objects.count() == 0


def test_it_refuses_when_data_exists_unless_clear_is_used():
    seed()

    with pytest.raises(CommandError, match="--clear"):
        seed()


@pytest.mark.parametrize("option", ["doctors", "patients", "days"])
def test_it_refuses_zero_or_negative_numbers(option):
    with pytest.raises(CommandError):
        seed(**{option: 0})


def test_it_is_atomic_so_a_failure_leaves_nothing_behind():
    with (
        patch(
            "clinic.management.commands.seed_demo.make_appointments",
            side_effect=RuntimeError("boom"),
        ),
        pytest.raises(RuntimeError),
    ):
        seed()

    assert counts() == dict.fromkeys(counts(), 0)


def queries_needed_for(patients):
    with CaptureQueriesContext(connection) as queries:
        seed(doctors=2, patients=patients, days=4)
    clear_demo_data()
    return len(queries)


def test_the_number_of_queries_does_not_grow_with_the_number_of_patients():
    assert queries_needed_for(50) == queries_needed_for(500)
