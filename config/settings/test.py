from pathlib import Path

import environ

# Pytest does not load .env by itself. Real environment variables win over .env.
environ.Env.read_env(Path(__file__).resolve().parent.parent.parent / ".env")

from .base import *  # noqa: E402, F403

SECRET_KEY = "test-only-fake-secret-key"  # noqa: S105
DEBUG = False
ALLOWED_HOSTS = ["testserver"]

PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
