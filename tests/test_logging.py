import json
import logging
import sys

from config.logging_utils import JsonFormatter, RequestIDFilter
from config.middleware import request_id_var


def make_record(message="hello %s", args=("world",), exc_info=None):
    return logging.LogRecord("clinic.test", logging.WARNING, __file__, 1, message, args, exc_info)


def test_filter_uses_a_dash_outside_a_request():
    record = make_record()

    assert RequestIDFilter().filter(record) is True
    assert record.request_id == "-"


def test_filter_copies_the_current_request_id():
    token = request_id_var.set("abcd1234")
    try:
        record = make_record()
        RequestIDFilter().filter(record)
    finally:
        request_id_var.reset(token)

    assert record.request_id == "abcd1234"


def test_json_formatter_writes_one_json_object_with_the_required_fields():
    record = make_record()
    record.request_id = "abcd1234"

    line = JsonFormatter().format(record)
    data = json.loads(line)

    assert "\n" not in line
    assert data["message"] == "hello world"
    assert data["level"] == "WARNING"
    assert data["logger"] == "clinic.test"
    assert data["request_id"] == "abcd1234"
    assert "time" in data


def test_json_formatter_uses_a_dash_when_there_is_no_request_id():
    data = json.loads(JsonFormatter().format(make_record()))

    assert data["request_id"] == "-"


def test_json_formatter_keeps_a_traceback_on_one_line():
    try:
        raise ValueError("boom")
    except ValueError:
        record = make_record(exc_info=sys.exc_info())

    line = JsonFormatter().format(record)

    assert "\n" not in line
    assert "ValueError: boom" in json.loads(line)["exception"]


def test_json_formatter_does_not_write_extra_attributes():
    record = make_record()
    record.authorization = "Bearer secret-token"

    assert "secret-token" not in JsonFormatter().format(record)
