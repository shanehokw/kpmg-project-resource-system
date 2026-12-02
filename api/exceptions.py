"""One error body for every API failure (docs/PLAN.md section 7, ADR 0006).

{"error": {"code", "message", "fields", "details", "request_id"}}

Domain errors from the services keep their own status and code. DRF and
Django errors (authentication, permissions, validation, 404, 405) are mapped
to an ErrorCode, so clients only ever branch on one set of codes.
"""

from typing import Any

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.http import Http404
from rest_framework import exceptions
from rest_framework.response import Response
from rest_framework.views import exception_handler

from core.exceptions import DomainError, ErrorCode

MESSAGE_INVALID_INPUT = "Some fields are missing or invalid."
NON_FIELD_ERRORS_KEY = "non_field_errors"

# Checked in order, so subclasses come before their parents.
ERROR_CODES_BY_EXCEPTION: tuple[tuple[type[Exception], ErrorCode], ...] = (
    (exceptions.NotAuthenticated, ErrorCode.NOT_AUTHENTICATED),
    (exceptions.AuthenticationFailed, ErrorCode.NOT_AUTHENTICATED),
    (exceptions.PermissionDenied, ErrorCode.NOT_ALLOWED),
    (DjangoPermissionDenied, ErrorCode.NOT_ALLOWED),
    (exceptions.NotFound, ErrorCode.NOT_FOUND),
    (Http404, ErrorCode.NOT_FOUND),
    (exceptions.MethodNotAllowed, ErrorCode.METHOD_NOT_ALLOWED),
    (exceptions.Throttled, ErrorCode.THROTTLED),
    (exceptions.ValidationError, ErrorCode.INVALID_INPUT),
    (exceptions.ParseError, ErrorCode.INVALID_INPUT),
)


def build_error_body(
    *,
    code: ErrorCode,
    message: str,
    request,
    fields: dict[str, Any] | None = None,
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "error": {
            "code": code,
            "message": message,
            "fields": fields or {},
            "details": details or {},
            # Set by the request-ID middleware once it exists (PLAN.md Tier 2).
            "request_id": getattr(request, "request_id", None),
        }
    }


def _find_error_code(exc: Exception) -> ErrorCode:
    for exception_class, code in ERROR_CODES_BY_EXCEPTION:
        if isinstance(exc, exception_class):
            return code
    return ErrorCode.INVALID_INPUT


def _list_field_errors(data: Any) -> dict[str, Any]:
    """DRF gives a dict of field errors, or a list for errors on the whole body."""
    if isinstance(data, dict):
        return data
    return {NON_FIELD_ERRORS_KEY: data}


def handle_api_exception(exc: Exception, context: dict) -> Response | None:
    """DRF exception handler. Returns None for unexpected errors, which give a 500."""
    request = context.get("request")
    if isinstance(exc, DomainError):
        return Response(
            build_error_body(
                code=exc.code,
                message=exc.message,
                fields={exc.field: [exc.message]} if exc.field else None,
                details=exc.details,
                request=request,
            ),
            status=exc.http_status,
        )

    response = exception_handler(exc, context)
    if response is None:
        return None
    if isinstance(exc, exceptions.ValidationError):
        message = MESSAGE_INVALID_INPUT
        fields = _list_field_errors(response.data)
    else:
        message = str(response.data.get("detail", "")) or str(exc)
        fields = None
    response.data = build_error_body(
        code=_find_error_code(exc), message=message, fields=fields, request=request
    )
    return response
