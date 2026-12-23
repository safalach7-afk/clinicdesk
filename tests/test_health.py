import logging
from unittest.mock import patch

import pytest
from django.db import OperationalError

SECRET_TEXT = "password=hunter2 host=10.0.0.5"


@pytest.mark.django_db
def test_healthz_returns_200_when_database_works(client):
    response = client.get("/healthz/")  # no login needed

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_healthz_returns_503_when_database_fails(client):
    with patch("config.views.connection") as fake_connection:
        fake_connection.cursor.side_effect = OperationalError(SECRET_TEXT)

        response = client.get("/healthz/")

    assert response.status_code == 503
    assert response.json() == {"status": "error"}


def test_healthz_never_shows_the_exception_message(client):
    with patch("config.views.connection") as fake_connection:
        fake_connection.cursor.side_effect = OperationalError(SECRET_TEXT)

        response = client.get("/healthz/")

    assert "hunter2" not in response.content.decode()
    assert "10.0.0.5" not in response.content.decode()


def test_healthz_failure_is_logged(client, caplog):
    with patch("config.views.connection") as fake_connection:
        fake_connection.cursor.side_effect = OperationalError(SECRET_TEXT)

        with caplog.at_level(logging.ERROR):
            client.get("/healthz/")

    assert "Health check failed" in caplog.text
    assert "hunter2" in caplog.text  # the details are in the log, not in the response


@pytest.mark.django_db
def test_healthz_is_not_cached(client):
    response = client.get("/healthz/")

    cache_control = response["Cache-Control"]
    assert "no-store" in cache_control
    assert "max-age=0" in cache_control
