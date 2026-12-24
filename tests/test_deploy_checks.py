import os
import subprocess
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def test_deploy_check_with_prod_settings_has_no_warnings():
    """Run `check --deploy` with prod settings in a fresh process and fail on any warning."""
    env = {
        "PATH": os.environ.get("PATH", ""),
        "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),  # Python needs this on Windows
        # Fake values: long and random-looking enough to pass the SECRET_KEY check.
        "DJANGO_SECRET_KEY": "ci-only-fake-key-" + "0123456789abcdef" * 4,
        "DJANGO_ALLOWED_HOSTS": "clinicdesk.example",
        "DATABASE_URL": "postgres://user:pass@localhost:5432/db",
    }

    result = subprocess.run(  # noqa: S603
        [
            sys.executable,
            "manage.py",
            "check",
            "--deploy",
            "--fail-level",
            "WARNING",
            "--settings=config.settings.prod",
        ],
        capture_output=True,
        text=True,
        env=env,
        cwd=BASE_DIR,
        check=False,
    )

    assert result.returncode == 0, result.stdout + result.stderr
