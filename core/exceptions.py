"""Domain exceptions raised by services (ADR 0001, ADR 0006).

Services raise these and never return HTTP responses. Template views turn
them into messages and status codes; the API's exception handler turns them
into the JSON error body. Each class has one HTTP status, and each instance
carries an `ErrorCode` and an optional `details` dict for the API body.

Plain Python with no Django dependency.
"""

from enum import StrEnum
from http import HTTPStatus
from typing import Any


class ErrorCode(StrEnum):
    """Stable machine-readable codes returned by the API."""

    NOT_AUTHENTICATED = "not_authenticated"
    NOT_ALLOWED = "not_allowed"
    NOT_FOUND = "not_found"
    METHOD_NOT_ALLOWED = "method_not_allowed"
    THROTTLED = "throttled"
    INVALID_INPUT = "invalid_input"
    RULE_VIOLATION = "rule_violation"
    INVALID_DURATION = "invalid_duration"
    INVALID_TRANSITION = "invalid_transition"
    DUPLICATE_USERNAME = "duplicate_username"
    DUPLICATE_PROJECT_CODE = "duplicate_project_code"
    DUPLICATE_ASSIGNMENT = "duplicate_assignment"
    DUPLICATE_TIMESHEET = "duplicate_timesheet"


class DomainError(Exception):
    """Base class for every error a service raises on purpose."""

    http_status: HTTPStatus = HTTPStatus.BAD_REQUEST
    default_code: ErrorCode = ErrorCode.RULE_VIOLATION

    def __init__(
        self,
        message: str,
        *,
        code: ErrorCode | None = None,
        field: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code or self.default_code
        # The input field the error is about, for form and API field errors.
        self.field = field
        self.details = details or {}


class RuleViolation(DomainError):
    """The input breaks a business rule (400)."""


class NotAllowed(DomainError):
    """The actor can see the record but their role cannot take this action (403)."""

    http_status = HTTPStatus.FORBIDDEN
    default_code = ErrorCode.NOT_ALLOWED


class NotFound(DomainError):
    """The record does not exist or is outside the actor's scope (404, ADR 0006)."""

    http_status = HTTPStatus.NOT_FOUND
    default_code = ErrorCode.NOT_FOUND


class Conflict(DomainError):
    """The change clashes with existing data, such as a duplicate week (409)."""

    http_status = HTTPStatus.CONFLICT


class InvalidTransition(Conflict):
    """The record's status does not allow this action (409)."""

    default_code = ErrorCode.INVALID_TRANSITION
