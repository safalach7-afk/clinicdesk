from .base import *  # noqa: F403
from .base import env

# Raises ImproperlyConfigured when the variable is missing.
SECRET_KEY = env("DJANGO_SECRET_KEY")

# Never taken from the environment in production.
DEBUG = False

ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=[])
