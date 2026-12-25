# 0004. pytest and factory_boy for tests

- Status: Accepted
- Date: 2026-12-21

## Context
Every task from now on needs tests for its new code. Tests must be short, easy to read and fast to write, and they need valid test data such as users with unique emails.

## Decision
We will use pytest with pytest-django, configured with `config.settings.test`, `--strict-markers` and `-ra`. Test objects are created with factory_boy factories, for example `UserFactory` with a `Sequence` for unique emails. Settings behaviour is tested in a subprocess.

## Consequences
- Less boilerplate than class-based tests, plus fixtures and `parametrize` for many cases in one test.
- Factories give valid, unique objects without hand-written setup in every test.
- Downside: extra dependencies, and a style that differs from the Django documentation. Factories can also hide which data a test really needs, and they must be updated when a model changes.

## Alternatives considered
- Django's `TestCase` with `manage.py test`: no extra packages, but more boilerplate and weaker parametrization.
- JSON fixtures with `loaddata`: break easily whenever a model changes and are hard to read.
