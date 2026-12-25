import logging
import re

import pytest
from django.http import HttpResponse
from django.test import RequestFactory

from config.logging_utils import RequestIDFilter
from config.middleware import REQUEST_ID_HEADER, RequestIDMiddleware, request_id_var

VALID_ID = "abcd1234-ef56-7890"


def ok_view(request):
    return HttpResponse("ok")


def call(middleware, request_id=None):
    headers = {} if request_id is None else {REQUEST_ID_HEADER: request_id}
    return middleware(RequestFactory().get("/", headers=headers))


@pytest.mark.parametrize("good_id", ["abcdefgh", "a" * 64, VALID_ID])
def test_valid_incoming_id_is_kept(good_id):
    response = call(RequestIDMiddleware(ok_view), good_id)

    assert response[REQUEST_ID_HEADER] == good_id


@pytest.mark.parametrize(
    "bad_id",
    [
        "",
        "short",
        "a" * 65,
        "has spaces in it!",
        "semi;colon-1234567",
        "abcdefgh\n",
        "line\nbreak-12345678",
    ],
)
def test_invalid_incoming_id_is_replaced(bad_id):
    response = call(RequestIDMiddleware(ok_view), bad_id)

    new_id = response[REQUEST_ID_HEADER]
    assert new_id != bad_id
    assert re.fullmatch(r"[0-9a-f]{32}", new_id)


def test_response_always_has_an_id_even_without_a_header():
    response = call(RequestIDMiddleware(ok_view))

    assert re.fullmatch(r"[0-9a-f]{32}", response[REQUEST_ID_HEADER])


def test_view_can_see_the_id_while_the_request_runs():
    seen = []

    def view(request):
        seen.append((request_id_var.get(), request.id))
        return HttpResponse("ok")

    response = call(RequestIDMiddleware(view), VALID_ID)

    assert seen == [(VALID_ID, VALID_ID)]
    assert response[REQUEST_ID_HEADER] == VALID_ID


def test_request_id_appears_in_the_log_record(caplog):
    caplog.handler.addFilter(RequestIDFilter())
    logger = logging.getLogger("clinic.test")

    def logging_view(request):
        logger.warning("something happened")
        return HttpResponse("ok")

    response = call(RequestIDMiddleware(logging_view), VALID_ID)

    records = [record for record in caplog.records if record.name == "clinic.test"]
    assert len(records) == 1
    assert records[0].request_id == VALID_ID
    assert response[REQUEST_ID_HEADER] == VALID_ID


def test_context_variable_is_empty_again_after_a_request():
    call(RequestIDMiddleware(ok_view), VALID_ID)

    assert request_id_var.get() == "-"


def test_context_variable_is_empty_again_after_an_exception():
    seen = []

    def broken_view(request):
        seen.append(request_id_var.get())
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError):
        call(RequestIDMiddleware(broken_view), VALID_ID)

    assert seen == [VALID_ID]
    assert request_id_var.get() == "-"


def test_id_does_not_leak_into_the_next_request():
    middleware = RequestIDMiddleware(ok_view)

    first = call(middleware, VALID_ID)
    second = call(middleware)

    assert first[REQUEST_ID_HEADER] == VALID_ID
    assert second[REQUEST_ID_HEADER] != VALID_ID


@pytest.mark.django_db
@pytest.mark.parametrize("path", ["/healthz/", "/nope/"])
def test_real_stack_adds_the_header_also_to_404(client, path):
    response = client.get(path, headers={REQUEST_ID_HEADER: VALID_ID})

    assert response[REQUEST_ID_HEADER] == VALID_ID
    assert request_id_var.get() == "-"
