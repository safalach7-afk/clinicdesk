# ORM notes

## Reports in `clinic/reports.py`
- Every report runs in one query and calculates totals in the database.
- `doctor_utilisation` uses one `Subquery` per total. A join of schedules and appointments would multiply the rows (4 blocks x 5 appointments = 20 rows) and inflate the totals.
- Months and week boundaries use Kathmandu midnight. 00:30 on 1 February in Kathmandu is 31 January in UTC.
- Known limit: `doctor_utilisation` ignores time off.

## Measurement: `patients_with_next_appointment()` on the seeded data
Data: `seed_demo --clear` (10,000 patients, 39,386 appointments), `ANALYZE` before each run, best of 3 runs, `qs.explain(analyze=True)`.

| | Before | After |
|---|---|---|
| Index used | `clinic_appt_patient_start_idx` (from Day 9) | `clinic_appt_pat_active_idx` (partial) |
| Execution time | 98.5 ms | 89.2 ms |

Plan before (short): `SubPlan 1` -> `Limit` -> `Index Scan using clinic_appt_patient_start_idx`, with `Filter: (status)::text <> 'cancelled'::text` and a heap fetch for every row.

Plan after (short): `SubPlan 1` -> `Limit` -> `Index Only Scan using clinic_appt_pat_active_idx`, `Heap Fetches: 0`. The cancelled rows are not in the index, so the filter step is gone and PostgreSQL can answer the first subquery from the index alone.

What I learned: The partial index is smaller because cancelled rows are excluded, and because it matches the `upcoming()` filter exactly, PostgreSQL can do an index-only scan instead of fetching rows from the heap. The gain here is modest because the Day 9 index on `(patient, start)` already made the lookup fast; with many more appointments per patient (for example 1,000,000 rows), the index-only scan would matter much more because it avoids heap reads on rows that would otherwise be filtered out.
