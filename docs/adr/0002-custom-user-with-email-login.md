# 0002. Custom user model that logs in with an email address

- Status: Accepted
- Date: 2026-12-22

## Context
Django's default user logs in with a username. Patients and doctors know their email, not a username. Changing `AUTH_USER_MODEL` after the first `migrate` is painful because many tables point to the user table. The project had no real data yet, so this was the cheapest moment to choose.

## Decision
We will use `accounts.User(AbstractUser)` with `username = None`, `USERNAME_FIELD = "email"`, a `full_name` field and a custom manager that normalises the email. A `UniqueConstraint(Lower("email"))` makes the database itself refuse emails that differ only in letter case.

## Consequences
- Login with email, and case-insensitive uniqueness is guaranteed by the database, not only by Python code.
- We can add fields later (phone, role) without swapping the user model.
- Downside: the model, manager and admin forms are now our code to maintain, and third-party packages that assume a `username` need extra care.

## Alternatives considered
- Default `auth.User` with a username: no work today, but swapping later on a live database is very risky.
- Default user plus a `Profile` table: login by email would still need a custom backend, and the email is not unique by default.
