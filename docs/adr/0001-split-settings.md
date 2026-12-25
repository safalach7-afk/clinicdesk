# 0001. Split settings into base, dev, prod and test

- Status: Accepted
- Date: 2026-12-21

## Context
One `settings.py` mixed shared options with secrets and development shortcuts. We need `DEBUG` to be impossible to switch on in production, and a fast, fake configuration for tests.

## Decision
We will use a package `config/settings/` with `base.py` (shared, no secrets), `dev.py` (reads `.env`), `prod.py` (real environment variables only, `DEBUG = False`) and `test.py` (fake `SECRET_KEY`, fast password hasher). `manage.py` uses dev, `wsgi.py` and `asgi.py` use prod, and pytest uses test.

## Consequences
- Production refuses to start without `DJANGO_SECRET_KEY`, and a `DEBUG=True` variable is ignored there.
- The behaviour of each settings file can be tested in a subprocess.
- Downside: more files to keep in sync. A new setting must go in the right file, and it is easy to forget one.

## Alternatives considered
- One `settings.py` with `if DEBUG:` branches: simpler, but development and production behaviour mix and are hard to test.
- One file driven only by environment variables: fewer files, but test-only and dev-only defaults still need a place to live.
