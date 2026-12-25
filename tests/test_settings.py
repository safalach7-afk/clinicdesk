import json
import os
import subprocess
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def load_setting(settings_module, env_vars, name):
    """Run a settings module in a fresh Python process and return the finished process.

    Only the variables in env_vars (plus PATH and SYSTEMROOT) are visible to the child,
    so the test controls the environment exactly. The setting is printed as JSON.
    """
    env = {
        "PATH": os.environ.get("PATH", ""),
        "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),  # Python needs this on Windows
        "DATABASE_URL": "postgres://user:pass@localhost:5432/db",  # needed by base.py
        **env_vars,
    }
    code = (
        "import importlib, json; "
        f"module = importlib.import_module({settings_module!r}); "
        f"print(json.dumps(module.{name}))"
    )
    return subprocess.run(  # noqa: S603
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        env=env,
        cwd=BASE_DIR,
        check=False,
    )


def test_prod_refuses_to_load_without_secret_key():
    result = load_setting("config.settings.prod", {}, "SECRET_KEY")

    assert result.returncode != 0
    assert "ImproperlyConfigured" in result.stderr
    assert "DJANGO_SECRET_KEY" in result.stderr


def test_prod_debug_stays_false_even_if_environment_says_true():
    env_vars = {"DJANGO_SECRET_KEY": "some-secret", "DJANGO_DEBUG": "True"}

    result = load_setting("config.settings.prod", env_vars, "DEBUG")

    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) is False


def test_allowed_hosts_becomes_a_list_of_two_hosts():
    env_vars = {
        "DJANGO_SECRET_KEY": "some-secret",
        "DJANGO_ALLOWED_HOSTS": "a.example,b.example",
    }

    result = load_setting("config.settings.prod", env_vars, "ALLOWED_HOSTS")

    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == ["a.example", "b.example"]


def test_prod_logs_are_json():
    result = load_setting("config.settings.prod", {"DJANGO_SECRET_KEY": "some-secret"}, "LOGGING")

    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["handlers"]["console"]["formatter"] == "json"
