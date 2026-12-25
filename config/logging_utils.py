"""Logging helpers: put the request id into every log record, and write JSON logs."""

import json
import logging
from datetime import UTC, datetime

from .middleware import request_id_var


class RequestIDFilter(logging.Filter):
    """Copy the current request id into every log record ("-" outside a request)."""

    def filter(self, record):
        request = getattr(record, "request", None)
        request_id = getattr(request, "id", None)
        record.request_id = request_id if request_id else request_id_var.get()
        return True


class JsonFormatter(logging.Formatter):
    """Write one JSON object per line.

    Only a fixed list of fields is written. Extra attributes of the record (for example
    the request object Django attaches to some errors) are never dumped, so request
    bodies, passwords and the Authorization header cannot end up in the logs.
    """

    def format(self, record):
        data = {
            "time": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "request_id": getattr(record, "request_id", "-"),
            "message": record.getMessage(),
        }
        if record.exc_info:
            # json.dumps turns the line breaks of the traceback into \n, so it stays one line.
            data["exception"] = self.formatException(record.exc_info)
        return json.dumps(data)
