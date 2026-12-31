import re

import pytest
from django.db import IntegrityError, connection, transaction

from clinic.record_numbers import format_record_number, next_record_number, next_record_numbers
from clinic.tests.factories import PatientFactory

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(
    ("number", "text"),
    [(1, "CD-000001"), (123, "CD-000123"), (999999, "CD-999999"), (1234567, "CD-1234567")],
)
def test_format_is_cd_and_six_digits(number, text):
    assert format_record_number(number) == text


def test_record_code_shows_the_formatted_number():
    patient = PatientFactory()

    assert re.fullmatch(r"CD-\d{6,}", patient.record_code)
    assert patient.record_code == f"CD-{patient.record_number:06d}"


def test_two_new_patients_get_different_increasing_numbers():
    first, second = PatientFactory.create_batch(2)

    assert first.record_number != second.record_number
    assert second.record_number > first.record_number


def test_next_record_number_follows_the_database_sequence():
    first = next_record_number()
    second = next_record_number()

    assert second == first + 1


def test_the_sequence_exists_in_the_database():
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT 1 FROM pg_sequences WHERE sequencename = 'clinic_patient_record_number_seq'"
        )
        assert cursor.fetchone() is not None


def test_a_deleted_number_is_never_reused():
    # max() + 1 would hand out the same number again. A sequence does not.
    last = PatientFactory()
    number = last.record_number
    last.delete()

    assert PatientFactory().record_number > number


def test_a_rolled_back_save_leaves_a_gap_but_never_a_duplicate():
    first = PatientFactory()
    with pytest.raises(RuntimeError), transaction.atomic():
        PatientFactory()
        raise RuntimeError("roll back")

    second = PatientFactory()

    assert second.record_number > first.record_number + 1


def test_database_refuses_a_duplicate_record_number():
    first = PatientFactory()

    with pytest.raises(IntegrityError), transaction.atomic():
        PatientFactory(record_number=first.record_number)


def test_database_refuses_a_missing_record_number():
    with pytest.raises(IntegrityError), transaction.atomic():
        PatientFactory(record_number=None)


def test_next_record_numbers_gives_the_amount_asked_in_one_query(django_assert_num_queries):
    with django_assert_num_queries(1):
        numbers = next_record_numbers(50)

    assert len(set(numbers)) == 50
    assert numbers == sorted(numbers)


def test_next_record_numbers_for_zero_is_empty_and_runs_no_query(django_assert_num_queries):
    with django_assert_num_queries(0):
        assert next_record_numbers(0) == []
