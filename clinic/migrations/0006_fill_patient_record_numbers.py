from django.db import migrations

SEQUENCE = "clinic_patient_record_number_seq"
BATCH_SIZE = 500


def fill_record_numbers(apps, schema_editor):
    """Number the existing patients in (created_at, id) order, using the sequence.

    Uses the historical model from `apps`, never a direct import of clinic.models.
    """
    Patient = apps.get_model("clinic", "Patient")
    connection = schema_editor.connection
    patients = Patient.objects.using(connection.alias)

    ids = list(
        patients.filter(record_number__isnull=True)
        .order_by("created_at", "id")
        .values_list("pk", flat=True)
    )
    with connection.cursor() as cursor:
        for start in range(0, len(ids), BATCH_SIZE):
            batch = []
            for pk in ids[start : start + BATCH_SIZE]:
                cursor.execute("SELECT nextval(%s::regclass)", [SEQUENCE])
                batch.append(Patient(pk=pk, record_number=cursor.fetchone()[0]))
            patients.bulk_update(batch, ["record_number"])


def clear_record_numbers(apps, schema_editor):
    """Reverse: remove the numbers and start the sequence again, so a re-run is the same."""
    Patient = apps.get_model("clinic", "Patient")
    Patient.objects.using(schema_editor.connection.alias).update(record_number=None)
    schema_editor.execute("ALTER SEQUENCE clinic_patient_record_number_seq RESTART WITH 1")


class Migration(migrations.Migration):
    dependencies = [
        ("clinic", "0005_patient_record_number_nullable"),
    ]

    operations = [
        migrations.RunPython(fill_record_numbers, clear_record_numbers),
    ]
