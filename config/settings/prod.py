from .base import *  # noqa: F403
from .base import build_logging, env

# Raises ImproperlyConfigured when the variable is missing.
SECRET_KEY = env("DJANGO_SECRET_KEY")

# Never taken from the environment in production.
DEBUG = False

ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=[])

# HTTPS and cookie security (these are what `manage.py check --deploy` looks at).
SECURE_SSL_REDIRECT = True
# A load balancer calls /healthz/ over plain HTTP, so do not redirect that one URL.
SECURE_REDIRECT_EXEMPT = [r"^healthz/$"]
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True

# One JSON object per line, for log tools.
LOGGING = build_logging("json")
