import pytest
from django.contrib.postgres.fields import DateTimeRangeField, RangeBoundary

from clinic.models import Appointment
from clinic.ranges import TsTzRange
from clinic.tests.factories import AppointmentFactory


def test_tstzrange_declares_its_sql_function_and_output_type():
    expression = TsTzRange("start", "end", RangeBoundary())

    assert TsTzRange.function == "TSTZRANGE"
    assert isinstance(expression.output_field, DateTimeRangeField)


@pytest.mark.django_db
def test_tstzrange_builds_a_half_open_range_in_the_database():
    appointment = AppointmentFactory()

    period = (
        Appointment.objects.annotate(period=TsTzRange("start", "end", RangeBoundary()))
        .get(pk=appointment.pk)
        .period
    )

    assert period.lower == appointment.start
    assert period.upper == appointment.end
    assert period.bounds == "[)"
