import logging
import time
from http import HTTPStatus

from django.core.exceptions import PermissionDenied
from django.http import Http404

from core.exceptions import NotAllowed, NotFound
from core.logs import REQUEST_ID_HEADER, choose_request_id, log_fields, use_request_id

logger = logging.getLogger(__name__)


def _find_log_level(status_code: int) -> int:
    if status_code >= HTTPStatus.INTERNAL_SERVER_ERROR:
        return logging.ERROR
    if status_code >= HTTPStatus.BAD_REQUEST:
        return logging.WARNING
    return logging.INFO


class RequestIdMiddleware:
    """Give each request an ID, return it in `X-Request-ID` and log the request.

    Listed first, so every later middleware, view and service logs with the
    ID, and API error bodies include it. The request line holds the method,
    path, status, time taken and user ID; never the query string or body.
    It is a warning for 4xx and an error for 5xx responses.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request_id = choose_request_id(request.headers.get(REQUEST_ID_HEADER))
        request.request_id = request_id
        started = time.monotonic()
        with use_request_id(request_id):
            response = self.get_response(request)
            response[REQUEST_ID_HEADER] = request_id
            user = getattr(request, "user", None)
            log_fields(
                logger,
                "http.request",
                level=_find_log_level(response.status_code),
                method=request.method,
                path=request.path,
                status=response.status_code,
                duration_ms=round((time.monotonic() - started) * 1000),
                user_id=user.pk if user is not None else None,
            )
            # Django would log 4xx and 5xx responses again after this
            # middleware returns, without the request ID. Errors raised as
            # exceptions are logged earlier, with their traceback and the ID.
            response._has_been_logged = True
        return response


class DomainErrorMiddleware:
    """Map NotFound to 404 and NotAllowed to 403 for template views (ADR 0006).

    Other domain errors (rule violations and conflicts) need the page's context
    to show a useful message, so each view handles those itself. The API has
    its own exception handler and never reaches this middleware.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_exception(self, request, exception):
        if isinstance(exception, NotFound):
            raise Http404(exception.message) from exception
        if isinstance(exception, NotAllowed):
            raise PermissionDenied(exception.message) from exception
        return None
