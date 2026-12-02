"""OpenAPI descriptions for the API views (drf-spectacular).

Shapes that only exist in the schema live here: the error body, the paginated
list and the common query parameters. The views stay as they are and carry an
`@extend_schema` decorator each.
"""

from drf_spectacular.utils import OpenApiParameter, OpenApiResponse
from rest_framework import serializers

from api.pagination import MAX_PAGE_SIZE, PAGE_SIZE
from api.serializers import ProjectSerializer, TimesheetSerializer
from core.exceptions import ErrorCode


class ErrorDetailSerializer(serializers.Serializer):
    code = serializers.ChoiceField(choices=[code.value for code in ErrorCode])
    message = serializers.CharField()
    fields = serializers.DictField(
        help_text="Field name to its messages. Entry errors are keyed by position."
    )
    details = serializers.DictField(
        help_text="Extra facts, such as `existing_id` on a duplicate or `date`."
    )
    request_id = serializers.CharField(
        allow_null=True, help_text="Same as the `X-Request-ID` response header."
    )


class ErrorSerializer(serializers.Serializer):
    error = ErrorDetailSerializer()


class PageSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    next = serializers.URLField(allow_null=True)
    previous = serializers.URLField(allow_null=True)


class PaginatedTimesheetSerializer(PageSerializer):
    results = TimesheetSerializer(many=True)


class PaginatedProjectSerializer(PageSerializer):
    results = ProjectSerializer(many=True)


def _error(description: str) -> OpenApiResponse:
    return OpenApiResponse(ErrorSerializer, description=description)


INVALID_INPUT = _error("A field is missing or malformed, or a business rule fails.")
NOT_AUTHENTICATED = _error("No token, or an invalid one.")
NOT_ALLOWED = _error("Your role cannot use this endpoint or take this action.")
NOT_FOUND = _error("The record does not exist or is outside your scope.")
CONFLICT = _error(
    "`duplicate_timesheet`: one exists for that project and week. "
    "`invalid_transition`: its status does not allow the action."
)

COMMON_ERRORS = {401: NOT_AUTHENTICATED, 403: NOT_ALLOWED}

PAGE_PARAMETERS = [
    OpenApiParameter("page", int, description="Page number, from 1."),
    OpenApiParameter(
        "page_size",
        int,
        description=f"Items per page; default {PAGE_SIZE}, at most {MAX_PAGE_SIZE}.",
    ),
]
