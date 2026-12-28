from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from .models import TimeOff, WeeklySchedule

KATHMANDU = ZoneInfo("Asia/Kathmandu")


def slots_for(doctor, local_date):
    """Return the bookable slot start times of a doctor on one day, sorted.

    `local_date` is a calendar date in Kathmandu. The result is a list of aware
    datetimes in Asia/Kathmandu. Runs at most 2 queries, however many blocks exist.
    """
    # Query 1: is the whole day inside a time off range? (both end dates included)
    if TimeOff.objects.filter(
        doctor=doctor, start_date__lte=local_date, end_date__gte=local_date
    ).exists():
        return []

    # Query 2: all blocks of this weekday, in one go.
    blocks = WeeklySchedule.objects.filter(doctor=doctor, weekday=local_date.weekday())

    slots = []
    for block in blocks:
        end = datetime.combine(local_date, block.end_time, tzinfo=KATHMANDU)
        step = timedelta(minutes=block.slot_minutes)
        current = datetime.combine(local_date, block.start_time, tzinfo=KATHMANDU)
        # A slot is only bookable if it ends before or exactly at the end of the block.
        while current + step <= end:
            slots.append(current)
            current += step
    return sorted(slots)
