import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from clinic.models import Department
from clinic.tests.factories import DepartmentFactory

pytestmark = pytest.mark.django_db


def test_database_refuses_names_that_differ_only_in_case():
    DepartmentFactory(name="Cardiology", slug="cardiology")

    # Plain save(): no Python check runs, so only the database can refuse it.
    with pytest.raises(IntegrityError), transaction.atomic():
        Department(name="CARDIOLOGY", slug="cardiology-2").save()


def test_database_refuses_a_duplicate_slug():
    DepartmentFactory(name="Cardiology", slug="cardiology")

    with pytest.raises(IntegrityError), transaction.atomic():
        Department(name="Heart", slug="cardiology").save()


def test_full_clean_refuses_a_duplicate_name_in_another_case():
    DepartmentFactory(name="Cardiology", slug="cardiology")

    with pytest.raises(ValidationError):
        Department(name="cardiology", slug="other").full_clean()


def test_different_names_are_allowed():
    DepartmentFactory(name="Cardiology", slug="cardiology")

    Department(name="Neurology", slug="neurology").full_clean()
