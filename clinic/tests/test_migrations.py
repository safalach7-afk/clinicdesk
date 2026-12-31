from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from importlib import import_module
from types import SimpleNamespace

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.db.migrations.loader import MigrationLoader
from django.test.utils import CaptureQueriesContext

from clinic.tests.factories import PatientFactory

NO_RECORD_NUMBER = ("clinic", "0004_appointment")
RECORD_NUMBER_DONE = ("clinic", "0007_patient_record_number_required_unique")
FEE_NULLABLE = ("clinic", "0008_appointment_fee_nullable")
FEE_DONE = ("clinic", "0010_appointment_fee_required")


@pytest.fixture
def migrator(transactional_db):
    """Move the test database to any migration. It is always put back to the latest one."""

    def migrate(*targets):
        targets = list(targets)
        executor = MigrationExecutor(connection)
        executor.migrate(targets)
        return executor.loader.project_state(targets).apps  # the historical models

    yield migrate

    executor = MigrationExecutor(connection)
    executor.migrate(executor.loader.graph.leaf_nodes())


def make_old_patients(apps):
    """Three patients made with historical models, then given a known created_at order."""
    Patient = apps.get_model("clinic", "Patient")
    first, second, third = (
        Patient.objects.create(
            full_name=f"Old Patient {n}",
            phone=f"98100000{n:02d}",
            date_of_birth=date(1990, 1, 1),
            sex="F",
        )
        for n in (1, 2, 3)
    )
    # update() does not touch auto_now_add. Order by (created_at, id) is: third, first, second.
    Patient.objects.filter(pk=third.pk).update(created_at=datetime(2020, 1, 1, tzinfo=UTC))
    Patient.objects.filter(pk__in=[first.pk, second.pk]).update(
        created_at=datetime(2021, 1, 1, tzinfo=UTC)
    )
    return first, second, third


def make_old_appointments(apps):
    """Two appointments with two doctors who have different fees. Returns {pk: doctor fee}."""
    User = apps.get_model("accounts", "User")
    Department = apps.get_model("clinic", "Department")
    Doctor = apps.get_model("clinic", "Doctor")
    Patient = apps.get_model("clinic", "Patient")
    Appointment = apps.get_model("clinic", "Appointment")

    staff = User.objects.create(email="staff@example.com", password="x")
    department = Department.objects.create(name="General", slug="general")
    patient = Patient.objects.create(
        full_name="Old Patient", phone="9810000001", date_of_birth=date(1990, 1, 1), sex="F"
    )
    expected = {}
    for number, fee in enumerate([Decimal("500.00"), Decimal("750.00")], start=1):
        doctor_user = User.objects.create(email=f"doctor{number}@example.com", password="x")
        doctor = Doctor.objects.create(
            user=doctor_user,
            department=department,
            nmc_number=f"2000{number}",
            consultation_fee=fee,
        )
        start = datetime(2027, 1, 4, 8 + number, 0, tzinfo=UTC)
        appointment = Appointment.objects.create(
            patient=patient,
            doctor=doctor,
            start=start,
            end=start + timedelta(minutes=30),
            created_by=staff,
        )
        expected[appointment.pk] = fee
    return expected


# ---------- record number ----------


def test_existing_patients_are_numbered_in_created_at_then_id_order(migrator):
    first, second, third = make_old_patients(migrator(NO_RECORD_NUMBER))

    new_apps = migrator(RECORD_NUMBER_DONE)

    Patient = new_apps.get_model("clinic", "Patient")
    numbers = dict(Patient.objects.values_list("pk", "record_number"))
    assert numbers == {third.pk: 1, first.pk: 2, second.pk: 3}


def test_a_new_patient_continues_after_the_old_numbers(migrator):
    make_old_patients(migrator(NO_RECORD_NUMBER))
    migrator(FEE_DONE)

    patient = PatientFactory()

    assert patient.record_number > 3  # there may be gaps, never a repeat


def test_the_record_number_migrations_can_be_reversed_without_losing_patients(migrator):
    make_old_patients(migrator(NO_RECORD_NUMBER))
    migrator(RECORD_NUMBER_DONE)

    old_apps = migrator(NO_RECORD_NUMBER)

    assert old_apps.get_model("clinic", "Patient").objects.count() == 3
    with connection.cursor() as cursor:
        columns = {
            column.name
            for column in connection.introspection.get_table_description(cursor, "clinic_patient")
        }
    assert "record_number" not in columns


# ---------- fee at booking ----------


def test_old_appointments_get_the_fee_of_their_doctor_and_it_stays_frozen(migrator):
    expected = make_old_appointments(migrator(RECORD_NUMBER_DONE))

    new_apps = migrator(FEE_DONE)

    Appointment = new_apps.get_model("clinic", "Appointment")
    Doctor = new_apps.get_model("clinic", "Doctor")
    assert dict(Appointment.objects.values_list("pk", "fee_at_booking")) == expected

    Doctor.objects.update(consultation_fee=Decimal("9999.00"))
    assert dict(Appointment.objects.values_list("pk", "fee_at_booking")) == expected


def test_the_fee_fill_is_one_update_query(migrator):
    old_apps = migrator(FEE_NULLABLE)
    expected = make_old_appointments(old_apps)
    fill = import_module("clinic.migrations.0009_fill_appointment_fee")

    with CaptureQueriesContext(connection) as queries:
        fill.copy_current_fee(old_apps, SimpleNamespace(connection=connection))

    assert len(queries) == 1
    assert queries[0]["sql"].lstrip().upper().startswith("UPDATE")
    Appointment = old_apps.get_model("clinic", "Appointment")
    assert dict(Appointment.objects.values_list("pk", "fee_at_booking")) == expected


def test_the_fee_fill_migration_is_reversed_by_clearing_the_fees(migrator):
    make_old_appointments(migrator(RECORD_NUMBER_DONE))
    migrator(FEE_DONE)

    old_apps = migrator(FEE_NULLABLE)

    Appointment = old_apps.get_model("clinic", "Appointment")
    assert Appointment.objects.count() == 2
    assert not Appointment.objects.filter(fee_at_booking__isnull=False).exists()


def test_every_operation_in_our_migrations_can_be_reversed():
    loader = MigrationLoader(None)
    for (app, name), migration in loader.disk_migrations.items():
        if app not in {"accounts", "clinic"}:
            continue
        for operation in migration.operations:
            assert operation.reversible, f"{app}.{name}: {operation!r} cannot be reversed"
