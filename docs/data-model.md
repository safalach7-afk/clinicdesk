# Data model

Built so far: `Department`, `Doctor`, `Patient`, `WeeklySchedule`, `TimeOff`. Planned: `Appointment`.

```mermaid
erDiagram
    USER |o--o| PATIENT : "optional login"
    USER ||--o| DOCTOR : "has profile"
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
        bigint doctor_id FK
        bigint patient_id FK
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

## `on_delete` choices

| Relation | on_delete | Reason |
|---|---|---|
| `Doctor.user` | `PROTECT` | A doctor's appointments are medical history. Deleting a login must not remove the doctor. Deactivate the user instead. |
| `Doctor.department` | `PROTECT` | Deleting a department must not delete its doctors. Set `is_active = False` instead. |
| `Patient.user` | `SET_NULL` | A patient record must survive when the login is deleted. The patient then becomes a "reception only" patient. |
| `WeeklySchedule.doctor` (built) | `CASCADE` | A schedule is only configuration. It has no value without its doctor. |
| `TimeOff.doctor` (built) | `CASCADE` | Same reason as the schedule. |
| `Appointment.doctor` (planned) | `PROTECT` | A past appointment is medical history and must never disappear. |
| `Appointment.patient` (planned) | `PROTECT` | Deleting a patient must not erase their visits. |

Nothing that holds medical history uses `CASCADE`.
