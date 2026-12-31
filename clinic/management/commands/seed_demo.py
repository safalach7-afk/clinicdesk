"""seed_demo: fill the development database with believable fake data."""

import random
from collections import Counter
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from time import perf_counter

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify

from clinic.models import Appointment, Department, Doctor, Patient, TimeOff, WeeklySchedule
from clinic.record_numbers import next_record_numbers
from clinic.timezones import KATHMANDU

BATCH_SIZE = 1000
DEMO_DOMAIN = "demo.clinicdesk.test"
DEMO_PASSWORD = "demo-password"  # noqa: S105  (a public demo password, development only)

WORKDAYS = (6, 0, 1, 2, 3, 4)  # Sunday to Friday, Python numbering. Saturday is off.
BLOCKS = ((time(8, 0), time(13, 0)), (time(14, 0), time(19, 0)))  # morning and afternoon
SLOT_LENGTHS = (10, 15, 20)  # all divide 300 minutes, so every block holds whole slots
FILL_RATE = 0.6  # about 60% of the slots get an appointment
MAX_TRIES = 20  # tries to find a patient who is free at a given time
FEES = (300, 500, 700, 1000, 1500)

DEPARTMENT_NAMES = (
    "Cardiology", "Dermatology", "ENT", "General Medicine", "Gynaecology",
    "Neurology", "Orthopaedics", "Paediatrics", "Psychiatry", "Ophthalmology",
)  # fmt: skip
FIRST_NAMES = (
    "Asha", "Bikash", "Chandra", "Dipesh", "Elina", "Furba", "Gita", "Hari", "Isha", "Janak",
    "Kamala", "Laxmi", "Manish", "Nirmala", "Okesh", "Pramila", "Rajan", "Sita", "Tara", "Utsav",
)  # fmt: skip
LAST_NAMES = (
    "Sharma", "Thapa", "Gurung", "Adhikari", "Poudel", "Shrestha", "Karki", "Rai", "Magar",
    "Bhandari", "Acharya", "Tamang", "Basnet", "Khadka", "Pandey", "Neupane",
)  # fmt: skip
REASONS = ("Check-up", "Fever", "Follow-up", "Back pain", "Skin rash", "Headache", "Blood test")


def make_rng(seed, part):
    """One random generator per part, so a change in one part never shifts the others."""
    return random.Random(f"{seed}:{part}")  # noqa: S311  (fake data, not security)


def random_name(rng):
    return f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}"


def has_data():
    return (
        get_user_model().objects.filter(email__endswith=f"@{DEMO_DOMAIN}").exists()
        or Department.objects.exists()
        or Doctor.objects.exists()
        or Patient.objects.exists()
    )


def clear_demo_data():
    """Delete ALL clinic data and the demo users. Appointments go first (PROTECT)."""
    Appointment.objects.all().delete()
    Patient.objects.all().delete()
    Doctor.objects.all().delete()  # also deletes schedules and time off (CASCADE)
    Department.objects.all().delete()
    get_user_model().objects.filter(email__endswith=f"@{DEMO_DOMAIN}").delete()


def make_patients(*, count, seed, names, logins):
    rng = make_rng(seed, "patients")
    # One query for all the numbers. Without this, the model default runs once per patient.
    numbers = next_record_numbers(count)
    phone_tails = rng.sample(range(10**8), count)  # unique, so every phone is unique
    first_day = date(1940, 1, 1).toordinal()
    last_day = date(2024, 12, 31).toordinal()
    patients = []
    for index in range(count):
        patients.append(
            Patient(
                user=logins.get(index),  # most patients have no login
                full_name=names[index],
                phone=f"{rng.choice(('97', '98'))}{phone_tails[index]:08d}",
                date_of_birth=date.fromordinal(rng.randint(first_day, last_day)),
                sex=rng.choice(Patient.Sex.values),
                record_number=numbers[index],
            )
        )
    return Patient.objects.bulk_create(patients, batch_size=BATCH_SIZE)


def pick_free_patient(rng, busy, start, end):
    """Index of a patient with no appointment overlapping [start, end), or None."""
    start_minute = int(start.timestamp() // 60)
    end_minute = int(end.timestamp() // 60)
    for _ in range(MAX_TRIES):
        index = rng.randrange(len(busy))
        # Half-open ranges: touching (end == other start) is not an overlap.
        if all(end_minute <= b_start or b_end <= start_minute for b_start, b_end in busy[index]):
            busy[index].append((start_minute, end_minute))
            return index
    return None  # nobody free: leave the slot empty, no database error needed


def make_appointments(
    *, seed, doctors, slot_lengths, off_days, patients, reception, first_day, days, today
):
    """Build appointments from the slot grid, in memory, so no constraint can be broken."""
    rng = make_rng(seed, "appointments")
    busy = [[] for _ in patients]
    appointments = []
    for number, doctor in enumerate(doctors):
        step = timedelta(minutes=slot_lengths[number])
        for offset in range(days):
            day = first_day + timedelta(days=offset)
            if day.weekday() not in WORKDAYS or day in off_days.get(number, ()):
                continue
            is_past = day < today
            for block_start, block_end in BLOCKS:
                current = datetime.combine(day, block_start, tzinfo=KATHMANDU)
                block_end_at = datetime.combine(day, block_end, tzinfo=KATHMANDU)
                while current + step <= block_end_at:
                    slot_end = current + step
                    if rng.random() < FILL_RATE:
                        index = pick_free_patient(rng, busy, current, slot_end)
                        if index is not None:
                            if is_past:
                                choices = (
                                    Appointment.Status.COMPLETED,
                                    Appointment.Status.NO_SHOW,
                                    Appointment.Status.CANCELLED,
                                )
                                weights = (75, 10, 15)
                            else:
                                choices = (Appointment.Status.BOOKED, Appointment.Status.CONFIRMED)
                                weights = (60, 40)
                            appointments.append(
                                Appointment(
                                    patient_id=patients[index].pk,
                                    doctor_id=doctor.pk,
                                    start=current,
                                    end=slot_end,
                                    status=rng.choices(choices, weights)[0],
                                    reason=rng.choice(REASONS),
                                    created_by_id=reception.pk,
                                    # bulk_create skips save(), so the fee is set here.
                                    fee_at_booking=doctor.consultation_fee,
                                )
                            )
                    current = slot_end
    return Appointment.objects.bulk_create(appointments, batch_size=BATCH_SIZE)


def build_demo_data(*, doctors, patients, days, seed):
    User = get_user_model()
    today = timezone.localdate()
    first_day = today - timedelta(days=days // 2)  # half the days in the past, half ahead
    password_hash = make_password(DEMO_PASSWORD)  # hashed ONCE, reused for every demo user

    people = make_rng(seed, "people")
    doctor_names = [random_name(people) for _ in range(doctors)]
    patient_names = [random_name(people) for _ in range(patients)]

    reception = User(
        email=f"reception@{DEMO_DOMAIN}",
        password=password_hash,
        full_name="Demo Reception",
        is_staff=True,
    )
    doctor_users = [
        User(email=f"doctor{n + 1}@{DEMO_DOMAIN}", password=password_hash, full_name=name)
        for n, name in enumerate(doctor_names)
    ]
    logins = {  # every 20th patient (5%) has a login
        index: User(
            email=f"patient{index + 1}@{DEMO_DOMAIN}",
            password=password_hash,
            full_name=patient_names[index],
        )
        for index in range(0, patients, 20)
    }
    users = [reception, *doctor_users, *logins.values()]
    User.objects.bulk_create(users, batch_size=BATCH_SIZE)

    departments = Department.objects.bulk_create(
        [Department(name=name, slug=slugify(name)) for name in DEPARTMENT_NAMES]
    )

    rng = make_rng(seed, "doctors")
    slot_lengths = [rng.choice(SLOT_LENGTHS) for _ in range(doctors)]
    fees = [Decimal(rng.choice(FEES)) for _ in range(doctors)]
    doctor_rows = Doctor.objects.bulk_create(
        [
            Doctor(
                user=doctor_users[n],
                department=departments[n % len(departments)],
                nmc_number=str(30000 + n),
                consultation_fee=fees[n],
                bio="Demo doctor.",
            )
            for n in range(doctors)
        ],
        batch_size=BATCH_SIZE,
    )

    schedules = WeeklySchedule.objects.bulk_create(
        [
            WeeklySchedule(
                doctor=doctor_rows[n],
                weekday=weekday,
                start_time=start,
                end_time=end,
                slot_minutes=slot_lengths[n],
            )
            for n in range(doctors)
            for weekday in WORKDAYS
            for start, end in BLOCKS
        ],
        batch_size=BATCH_SIZE,
    )

    rng = make_rng(seed, "time-off")
    time_off, off_days = [], {}
    for n in range(doctors):
        if n % 4 == 1:  # every 4th doctor takes 3 days off
            start = first_day + timedelta(days=rng.randrange(max(1, days - 2)))
            time_off.append(
                TimeOff(
                    doctor=doctor_rows[n],
                    start_date=start,
                    end_date=start + timedelta(days=2),
                    reason="Annual leave",
                )
            )
            off_days[n] = {start + timedelta(days=k) for k in range(3)}
    TimeOff.objects.bulk_create(time_off, batch_size=BATCH_SIZE)

    patient_rows = make_patients(count=patients, seed=seed, names=patient_names, logins=logins)

    appointments = make_appointments(
        seed=seed,
        doctors=doctor_rows,
        slot_lengths=slot_lengths,
        off_days=off_days,
        patients=patient_rows,
        reception=reception,
        first_day=first_day,
        days=days,
        today=today,
    )

    return {
        "users": len(users),
        "departments": len(departments),
        "doctors": len(doctor_rows),
        "weekly schedules": len(schedules),
        "time off": len(time_off),
        "patients": len(patient_rows),
        "appointments": len(appointments),
    }, Counter(appointment.status for appointment in appointments)


class Command(BaseCommand):
    help = "Fill the development database with believable fake data. DEBUG must be True."

    def add_arguments(self, parser):
        parser.add_argument("--doctors", type=int, default=30)
        parser.add_argument("--patients", type=int, default=10000)
        parser.add_argument(
            "--days", type=int, default=60, help="Total days, half in the past and half ahead."
        )
        parser.add_argument("--seed", type=int, default=42, help="Same seed, same data.")
        parser.add_argument(
            "--clear",
            action="store_true",
            help="First delete ALL clinic data and the demo users.",
        )

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("seed_demo only runs when DEBUG is True (development only).")
        for name in ("doctors", "patients", "days"):
            if options[name] < 1:
                raise CommandError(f"--{name} must be at least 1.")

        started = perf_counter()
        with transaction.atomic():  # all or nothing
            if options["clear"]:
                clear_demo_data()
            elif has_data():
                raise CommandError(
                    "The database already has clinic data. Use --clear to replace it."
                )
            counts, statuses = build_demo_data(
                doctors=options["doctors"],
                patients=options["patients"],
                days=options["days"],
                seed=options["seed"],
            )
        elapsed = perf_counter() - started

        for label, number in counts.items():
            self.stdout.write(f"{label:>17}: {number:,}")
        for status, number in sorted(statuses.items()):
            self.stdout.write(f"{'  ' + status:>17}: {number:,}")
        self.stdout.write(self.style.SUCCESS(f"Done in {elapsed:.1f} seconds."))
        self.stdout.write(f"Demo logins: doctor1@{DEMO_DOMAIN} / {DEMO_PASSWORD}")
