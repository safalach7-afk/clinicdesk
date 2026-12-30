# Why the record number is stored as an integer and not as the text "CD-000123":
# - the sequence gives integers, and integers sort and compare correctly;
# - "CD-" and the 6 digits are only a display format (Patient.record_code), so the
#   format can change later without rewriting a single row;
# - an integer is smaller, so the unique index is smaller and faster.
# Downside: searching for "CD-000123" means turning the text back into 123 first.

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("clinic", "0004_appointment"),
    ]

    operations = [
        migrations.RunSQL(
            sql="CREATE SEQUENCE clinic_patient_record_number_seq START WITH 1 INCREMENT BY 1",
            reverse_sql="DROP SEQUENCE clinic_patient_record_number_seq",
        ),
        migrations.AddField(
            model_name="patient",
            name="record_number",
            field=models.PositiveBigIntegerField(editable=False, null=True),
        ),
    ]
