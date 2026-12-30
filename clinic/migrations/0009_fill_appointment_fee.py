from django.db import migrations
from django.db.models import OuterRef, Subquery


def copy_current_fee(apps, schema_editor):
    """Give every old appointment the current fee of its doctor, in ONE UPDATE query.

    The fee at the time of booking is unknown for old rows, so the doctor's current fee is
    the best guess. Historical models only, never a direct import of clinic.models.
    """
    Appointment = apps.get_model("clinic", "Appointment")
    Doctor = apps.get_model("clinic", "Doctor")
    current_fee = Doctor.objects.filter(pk=OuterRef("doctor_id")).values("consultation_fee")[:1]
    Appointment.objects.using(schema_editor.connection.alias).filter(
        fee_at_booking__isnull=True
    ).update(fee_at_booking=Subquery(current_fee))


def clear_fee(apps, schema_editor):
    Appointment = apps.get_model("clinic", "Appointment")
    Appointment.objects.using(schema_editor.connection.alias).update(fee_at_booking=None)


class Migration(migrations.Migration):
    dependencies = [
        ("clinic", "0008_appointment_fee_nullable"),
    ]

    operations = [
        migrations.RunPython(copy_current_fee, clear_fee),
    ]
