from datetime import date

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from clinic.tests.factories import TimeOffFactory

pytestmark = pytest.mark.django_db


def test_database_refuses_a_last_date_before_the_first_date():
    with pytest.raises(IntegrityError), transaction.atomic():
        TimeOffFactory(start_date=date(2027, 1, 13), end_date=date(2027, 1, 12))


def test_database_accepts_a_single_day():
    time_off = TimeOffFactory(start_date=date(2027, 1, 13), end_date=date(2027, 1, 13))

    assert time_off.pk is not None


def test_full_clean_refuses_a_last_date_before_the_first_date():
    time_off = TimeOffFactory.build(start_date=date(2027, 1, 13), end_date=date(2027, 1, 12))

    with pytest.raises(ValidationError):
        time_off.full_clean()


def test_reason_is_optional():
    TimeOffFactory.build(reason="").full_clean()


def test_str_shows_both_dates():
    time_off = TimeOffFactory(start_date=date(2027, 1, 11), end_date=date(2027, 1, 13))

    text = str(time_off)

    assert "2027-01-11" in text
    assert "2027-01-13" in text
