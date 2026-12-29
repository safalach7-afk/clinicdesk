from django.contrib.postgres.fields import DateTimeRangeField
from django.db.models import Func


class TsTzRange(Func):
    """SQL TSTZRANGE(start, end, bounds): a time range made from two columns."""

    function = "TSTZRANGE"
    output_field = DateTimeRangeField()
