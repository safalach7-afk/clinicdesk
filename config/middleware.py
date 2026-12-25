import re
import uuid
from contextvars import ContextVar

REQUEST_ID_HEADER = "X-Request-ID"

# Only letters, digits and "-", 8 to 64 characters. Anything else could be used to
# fill our logs with junk or fake log lines, so we replace it.
VALID_REQUEST_ID = re.compile(r"^[A-Za-z0-9-]{8,64}$")

# "-" means "no request is running right now".
request_id_var: ContextVar[str] = ContextVar("request_id", default="-")


class RequestIDMiddleware:
    """Give every request an id, in the response header and in every log line."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        incoming = request.headers.get(REQUEST_ID_HEADER, "")
        # fullmatch, not match: "$" would also accept a trailing newline.
        request_id = incoming if VALID_REQUEST_ID.fullmatch(incoming) else uuid.uuid4().hex

        request.id = request_id
        token = request_id_var.set(request_id)
        try:
            response = self.get_response(request)
        finally:
            # Always reset, also when the view raises, so the id cannot leak
            # into the next request that runs on the same thread.
            request_id_var.reset(token)

        response[REQUEST_ID_HEADER] = request_id
        return response
