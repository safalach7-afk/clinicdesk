# 0003. PostgreSQL in development, tests and CI

- Status: Accepted
- Date: 2026-12-23

## Context
SQLite was the Django default, but later days use PostgreSQL-only features. If development and production use different databases, bugs show up only after deployment. The case-insensitive unique index, for example, behaves differently on SQLite.

## Decision
We will run PostgreSQL 17 (pinned to a fixed minor version) with Docker Compose for development, as a service container in GitHub Actions, and for pytest. The app reads one `DATABASE_URL` variable in `base.py`. The port is bound to `127.0.0.1` only, and credentials come from `.env`.

## Consequences
- The same database engine runs on every machine, in CI and in production.
- PostgreSQL features (partial and functional indexes, constraints) can be used and tested.
- Downside: Docker Desktop must be running, tests are slower than SQLite in memory, and the version is written in two files (`compose.yaml` and `ci.yml`) that must be changed together.

## Alternatives considered
- SQLite for development and tests, PostgreSQL only in production: fastest setup, but hides differences between the engines.
- PostgreSQL installed directly on each computer: no Docker needed, but versions and settings differ on every machine.
