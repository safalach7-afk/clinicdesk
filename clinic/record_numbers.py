from django.db import connection

SEQUENCE_NAME = "clinic_patient_record_number_seq"


def next_record_number():
    """Take the next number from the PostgreSQL sequence.

    A sequence hands out each number once, even when two requests ask at the same
    moment. A rolled-back save keeps its number, so there can be gaps, but never
    duplicates. `max() + 1` cannot promise that.
    """
    with connection.cursor() as cursor:
        cursor.execute("SELECT nextval(%s::regclass)", [SEQUENCE_NAME])
        return cursor.fetchone()[0]


def format_record_number(number):
    """5 -> "CD-000005". Larger numbers just get more digits."""
    return f"CD-{number:06d}"
