# Data model

Built so far: `Department`, `Doctor`, `Patient`, `WeeklySchedule`, `TimeOff`, `Appointment`. (Planned: none left from the original six.)

```mermaid
erDiagram
    USER |o--o| PATIENT : "optional login"
    USER ||--o| DOCTOR : "has profile"
    USER ||--o{ APPOINTMENT : "creates"
    DEPARTMENT ||--o{ DOCTOR : "has"
    DOCTOR ||--o{ WEEKLY_SCHEDULE : "works"
    DOCTOR ||--o{ TIME_OFF : "takes"
    DOCTOR ||--o{ APPOINTMENT : "sees"
    PATIENT ||--o{ APPOINTMENT : "books"
    

    USER {
        bigint id PK
        string email UK "unique ignoring case"
        string full_name
    }
    DEPARTMENT {
        bigint id PK
        string name UK "unique ignoring case"
        string slug UK
        boolean is_active
    }
    DOCTOR {
        bigint id PK
        bigint user_id FK "one to one"
        bigint department_id FK
        string nmc_number UK "digits only"
        decimal consultation_fee "0 to 10000"
        text bio
        boolean is_active
    }
    PATIENT {
        bigint id PK
        bigint user_id FK "optional, one to one"
        string full_name
        string phone "10 digits, 97 or 98"
        date date_of_birth
        string sex
        datetime created_at
        datetime updated_at
        bigint record_number UK "from a sequence, shown as CD-000123"
    }
    WEEKLY_SCHEDULE {
        bigint id PK
        bigint doctor_id FK
        int weekday "0 = Monday to 6 = Sunday"
        time start_time "06:00 to 21:00"
        time end_time "after start_time"
        int slot_minutes "10, 15, 20 or 30"
    }
    TIME_OFF {
        bigint id PK
        bigint doctor_id FK
        date start_date
        date end_date "not before start_date"
        string reason
    }
    APPOINTMENT {
        bigint id PK
        bigint patient_id FK
        bigint doctor_id FK
        bigint created_by_id FK
        datetime start
        datetime end "after start"
        string status
        string reason
        decimal fee_at_booking "doctor's fee when booked"
    }
```

## Database constraints

- `Department`: name is unique ignoring letter case (`Lower("name")`).
- `Doctor`: fee between 0 and 10,000 (`CheckConstraint`), NMC number digits only and unique.
- `Patient`: phone is exactly 10 digits starting with 97 or 98; the combination of lower-cased full name, phone and date of birth is unique.
- A date of birth in the future or more than 120 years ago is refused in `clean()`.
- `WeeklySchedule`: end after start, slot length 10/15/20/30, hours between 06:00 and 21:00, weekday 0 to 6 (all `CheckConstraint`s). In `clean()`: no overlapping blocks of the same doctor and weekday (touching is allowed) and the block must hold a whole number of slots.
- `TimeOff`: last date not before first date.
- Known limit: the overlap rule is checked in `clean()`, so two requests saving at the same moment could both pass. A PostgreSQL exclusion constraint would close that gap; we keep `clean()` for now.
- `Appointment`: end after start (`CheckConstraint`). Two `ExclusionConstraint`s (doctor, patient) refuse overlapping time ranges `[start, end)` when the status is not `cancelled`. Needs the `btree_gist` extension, created in migration `0003`.
- `Patient.record_number`: required and unique. The value comes from the PostgreSQL sequence `clinic_patient_record_number_seq` (never `max() + 1`), so two receptionists saving at once cannot get the same number. Gaps are possible. It is stored as an integer and shown as `CD-` plus 6 digits (`Patient.record_code`).
- `Appointment.fee_at_booking`: copied from the doctor's fee when the appointment is created, never below 0 (`CheckConstraint`).

## `on_delete` choices

| Relation | on_delete | Reason |
|---|---|---|
| `Doctor.user` | `PROTECT` | A doctor's appointments are medical history. Deleting a login must not remove the doctor. Deactivate the user instead. |
| `Doctor.department` | `PROTECT` | Deleting a department must not delete its doctors. Set `is_active = False` instead. |
| `Patient.user` | `SET_NULL` | A patient record must survive when the login is deleted. The patient then becomes a "reception only" patient. |
| `WeeklySchedule.doctor` (built) | `CASCADE` | A schedule is only configuration. It has no value without its doctor. |
| `TimeOff.doctor` (built) | `CASCADE` | Same reason as the schedule. |
| `Appointment.doctor` (built) | `PROTECT` | A past appointment is medical history and must never disappear. |
| `Appointment.patient` (built) | `PROTECT` | Deleting a patient must not erase their visits. |
| `Appointment.created_by` | `PROTECT` | Who booked it is part of the record. Deactivate users instead of deleting them. |

Nothing that holds medical history uses `CASCADE`.

## Why a check in Python is not enough to stop double booking
Before saving, the app could look for an overlapping appointment and refuse to save if it finds one. The problem is that the check and the save are two separate steps. If two receptionists book the same doctor at 09:00 at the same moment, both requests run the check and both see a free slot. Then both save, and the doctor is double booked, although each request looked correct on its own. This is called a race condition. A Python lock cannot fix it, because the other request may run in another process, and neither can see the other's unsaved row. Only the database sees every request, so the exclusion constraint makes PostgreSQL refuse the second insert, whichever code path tried it. The Python check is still useful to show a friendly message, but the constraint is the real rule.

## Review of `PROTECT` on `Appointment`
`Appointment.patient`, `.doctor` and `.created_by` all use `PROTECT`. An appointment is medical history, so deleting a person must never delete or damage it. The alternatives do not fit: `CASCADE` would erase the visits, and `SET_NULL` would leave an appointment with no patient or doctor, which has no meaning (and these columns are required). The downside is that a patient, doctor or user with appointments can no longer be deleted. Deactivate them instead (`is_active = False`). This is proven in `clinic/tests/test_on_delete.py`.
