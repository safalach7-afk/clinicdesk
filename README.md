# ClinicDesk

ClinicDesk is a clinic appointment booking application built with Django. It is a practice project developed during my Django internship to understand backend development, database management, authentication, and software development workflows.

## Technologies Used
- Python
- Django 5.2
- PostgreSQL 17 (Docker)
- Git and GitHub

## Getting Started

This project uses [uv](https://docs.astral.sh/uv/). Install it first if you do not have it.

### 1. Clone the repository
```bash
git clone https://github.com/safalach7-afk/clinicdesk.git
cd clinicdesk
```

### 2. Create and activate a virtual environment
**Windows:**
```powershell
python -m venv .venv
.venv\Scripts\activate
```

**Linux/macOS:**
```bash
python -m venv .venv
source .venv/bin/activate
```

### 3. Install dependencies
```bash
uv pip install -r requirements.txt
```

### 4. Set up environment variables
Copy `.env.example` to `.env`:

**Windows:**
```powershell
copy .env.example .env
```

**Linux/macOS:**
```bash
cp .env.example .env
```

Generate a new secret key:
```bash
python -c "from django.core.management.utils import get_random_secret_key as k; print(k())"
```

Open `.env` and replace `replace-with-your-secret-key` with the generated key. Set `DJANGO_DEBUG=True` for local development. Never commit `.env`.

### 5. Apply database migrations
```bash
uv run manage.py migrate
```

### 6. Start the development server
```bash
uv run manage.py runserver
```

Open http://127.0.0.1:8000/ in your browser.

## Time zone (`USE_TZ`)
With `USE_TZ = True`, Django stores all dates and times in the database in UTC and treats them as time-zone aware. Django then converts them to the local time zone (Asia/Kathmandu, set by `TIME_ZONE`) when it shows them, which avoids time-zone bugs.

## Settings and tests
Settings live in `config/settings/`: `base.py` (shared), `dev.py` (local, reads `.env`), `prod.py` (real environment only) and `test.py` (used by pytest).

Install the dev tools and run the checks:
```bash
uv pip install -r requirements-dev.txt
pre-commit install
ruff check .
ruff format --check .
pytest
```

## Database (PostgreSQL with Docker)
Development and tests use PostgreSQL 17 in Docker. You need Docker Desktop.

Add the database variables to your `.env` (see `.env.example`). Use the same password in `POSTGRES_PASSWORD` and in `DATABASE_URL`.

Start the database and wait until it is healthy:
```bash
docker compose up -d
docker compose ps
```

Run migrations and create an admin user:
```bash
python manage.py migrate
python manage.py createsuperuser
```

Run the tests (they use a separate `test_` database):
```bash
pytest
```

Check the app and its database at http://127.0.0.1:8000/healthz/ (200 means OK, 503 means the database is not reachable).

Stop the database and keep the data:
```bash
docker compose stop
```

Stop the database and delete all its data (the volume):
```bash
docker compose down -v
```

## PostgreSQL version
The database image is pinned to `postgres:17.12` in `compose.yaml` and in `.github/workflows/ci.yml`. Keep both the same, and upgrade them together on purpose.

## Continuous integration
GitHub Actions runs on every pull request: `lint` (Ruff) and `test` (missing migrations, deploy check, pytest against PostgreSQL). Run the same checks locally with `ruff check .`, `ruff format --check .` and `pytest`.

## Logging and request ids
Every response has an `X-Request-ID` header. A safe incoming `X-Request-ID` (8 to 64 letters, digits or `-`) is kept, anything else is replaced by a new id. The same id is in every log line of that request. Dev logs are one readable line, prod logs are one JSON object per line. Never log request bodies, passwords or the `Authorization` header.

## Architecture decisions
Short decision records are in `docs/adr/`. Copy `docs/adr/0000-template.md` to write a new one.

## Data model
The tables and the reason for every `on_delete` are in `docs/data-model.md`. `Department`, `Doctor` and `Patient` use database constraints (case-insensitive unique names, fee range, phone format, patient identity), so bad data is refused even if it skips Python validation.

## Schedules and slots
`clinic/scheduling.py` has `slots_for(doctor, local_date)`. It returns the sorted, bookable slot start times of one day as aware datetimes in `Asia/Kathmandu` (a 09:00 slot is 03:15 UTC), returns nothing on days inside time off, and runs at most 2 queries.

## Appointments
`Appointment` has database exclusion constraints, so PostgreSQL refuses two active appointments that overlap for the same doctor or the same patient (`[start, end)`, so back-to-back is fine; cancelled appointments do not block). They need the `btree_gist` extension, which a migration creates. Use `Appointment.objects.for_local_day(date)` to list a Kathmandu day.

## Record numbers and fees
Every patient has a unique record number from a database sequence, shown as `CD-000123` (`patient.record_code`). Every appointment stores the doctor's fee at booking time in `fee_at_booking`, so later fee changes do not rewrite history. Do not use `Appointment.objects.bulk_create()`, because it skips the code that copies the fee.

## Demo data
```bash
uv run manage.py seed_demo --clear
```
Creates 30 doctors with schedules and time off, 10,000 patients (about 5% with a login) and tens of thousands of appointments. Options: `--doctors`, `--patients`, `--days` (half past, half future), `--seed` (same seed gives the same data) and `--clear`. `--clear` deletes **all** clinic data and the demo users, so use it only on your development database. It refuses to run when `DEBUG` is `False` and runs in one transaction. Demo logins look like `doctor1@demo.clinicdesk.test` with the password `demo-password`.

## Reports
`clinic/reports.py` answers clinic questions inside the database, one query each: `doctor_utilisation`, `patients_with_next_appointment`, `no_show_rate_by_department`, `revenue_by_month` and `repeat_no_show_patients`. Months and weeks follow Kathmandu time. Measurements are in `docs/orm-notes.md`.
