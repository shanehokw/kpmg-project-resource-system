"""Integration API views (docs/PLAN.md section 7).

Each view checks the caller's role, parses input with a serializer, calls the
same selectors and services as the template UI with channel API, and returns
JSON. Domain errors become the error body in `api.exceptions`.
"""

from django.contrib.auth.decorators import login_not_required
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from api.pagination import StandardPagination
from api.permissions import (
    IsConsultant,
    IsProjectManager,
    IsProjectManagerOrAdministrator,
)
from api.schema import (
    COMMON_ERRORS,
    CONFLICT,
    INVALID_INPUT,
    NOT_FOUND,
    PAGE_PARAMETERS,
    PaginatedProjectSerializer,
    PaginatedTimesheetSerializer,
)
from api.serializers import (
    ProjectFilterSerializer,
    ProjectSerializer,
    RejectionSerializer,
    StatusFilterSerializer,
    TimesheetCreateSerializer,
    TimesheetFilterSerializer,
    TimesheetSerializer,
    TimesheetUpdateSerializer,
)
from audit.models import AuditChannel
from projects.selectors import (
    get_project_for_user,
    list_assigned_projects,
    list_visible_projects,
)
from timesheets import services
from timesheets.models import Timesheet
from timesheets.selectors import (
    get_timesheet_for_user,
    list_consultant_timesheets,
    list_pending_timesheets,
    list_project_timesheets,
)

CHANNEL = AuditChannel.API
CONSULTANT_TAG = "Consultant"
PROJECT_MANAGER_TAG = "Project Manager"


class ApiView(APIView):
    """Base view: the site's login redirect does not apply to the API.

    LoginRequiredMiddleware would send anonymous API callers to the login
    page; DRF's own authentication answers 401 instead.
    """

    @classmethod
    def as_view(cls, **initkwargs):
        return login_not_required(super().as_view(**initkwargs))


def _serialize_timesheet(request, timesheet: Timesheet) -> dict:
    """Read the timesheet again with its totals, as the caller sees it."""
    timesheet = get_timesheet_for_user(user=request.user, timesheet_id=timesheet.pk)
    return TimesheetSerializer(timesheet).data


def _paginate(
    request, view: APIView, records, serializer_class=TimesheetSerializer
) -> Response:
    paginator = StandardPagination()
    page = paginator.paginate_queryset(records, request, view=view)
    return paginator.get_paginated_response(serializer_class(page, many=True).data)


class MyProjectsView(ApiView):
    """GET /me/projects/: the consultant's active, current or upcoming projects."""

    permission_classes = [IsConsultant]

    @extend_schema(
        tags=[CONSULTANT_TAG],
        responses={200: ProjectSerializer(many=True), **COMMON_ERRORS},
    )
    def get(self, request):
        projects = list_assigned_projects(consultant=request.user)
        return Response(ProjectSerializer(projects, many=True).data)


class TimesheetCreateView(ApiView):
    """POST /timesheets/: create the caller's timesheet; submits by default."""

    permission_classes = [IsConsultant]

    @extend_schema(
        tags=[CONSULTANT_TAG],
        request=TimesheetCreateSerializer,
        responses={
            201: TimesheetSerializer,
            400: INVALID_INPUT,
            409: CONFLICT,
            **COMMON_ERRORS,
        },
    )
    def post(self, request):
        serializer = TimesheetCreateSerializer(data=request.data, user=request.user)
        serializer.is_valid(raise_exception=True)
        timesheet = services.create_timesheet(
            actor=request.user,
            project=serializer.validated_data["project_id"],
            week_start=serializer.validated_data["week_start"],
            entries=serializer.list_entries(),
            submit=serializer.validated_data["submit"],
            channel=CHANNEL,
        )
        return Response(
            _serialize_timesheet(request, timesheet), status=status.HTTP_201_CREATED
        )


class MyTimesheetsView(ApiView):
    """GET /me/timesheets/?status=: the consultant's own timesheets, paginated."""

    permission_classes = [IsConsultant]

    @extend_schema(
        tags=[CONSULTANT_TAG],
        parameters=[StatusFilterSerializer, *PAGE_PARAMETERS],
        responses={
            200: PaginatedTimesheetSerializer,
            400: INVALID_INPUT,
            **COMMON_ERRORS,
        },
    )
    def get(self, request):
        filters = StatusFilterSerializer(data=request.query_params)
        filters.is_valid(raise_exception=True)
        timesheets = list_consultant_timesheets(
            consultant=request.user, status=filters.validated_data.get("status")
        )
        return _paginate(request, self, timesheets)


class TimesheetUpdateView(ApiView):
    """PUT /timesheets/{id}/: replace a DRAFT or REJECTED timesheet's entries.

    Submits by default, so a client fixes a rejected timesheet and resubmits
    it in one call, using the ID from a 409 or from GET /me/timesheets/.
    """

    permission_classes = [IsConsultant]

    @extend_schema(
        tags=[CONSULTANT_TAG],
        request=TimesheetUpdateSerializer,
        responses={
            200: TimesheetSerializer,
            400: INVALID_INPUT,
            404: NOT_FOUND,
            409: CONFLICT,
            **COMMON_ERRORS,
        },
    )
    def put(self, request, timesheet_id: int):
        timesheet = get_timesheet_for_user(user=request.user, timesheet_id=timesheet_id)
        serializer = TimesheetUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        timesheet = services.update_timesheet(
            actor=request.user,
            timesheet=timesheet,
            entries=serializer.list_entries(),
            submit=serializer.validated_data["submit"],
            channel=CHANNEL,
        )
        return Response(_serialize_timesheet(request, timesheet))


class ProjectListView(ApiView):
    """GET /projects/?is_active=: the projects the caller may see, paginated.

    A PM sees the projects they manage and an Administrator sees all, by code.
    The IDs feed GET /projects/{id}/timesheets/.
    """

    permission_classes = [IsProjectManagerOrAdministrator]

    @extend_schema(
        tags=[PROJECT_MANAGER_TAG],
        parameters=[ProjectFilterSerializer, *PAGE_PARAMETERS],
        responses={
            200: PaginatedProjectSerializer,
            400: INVALID_INPUT,
            **COMMON_ERRORS,
        },
    )
    def get(self, request):
        filters = ProjectFilterSerializer(data=request.query_params)
        filters.is_valid(raise_exception=True)
        projects = list_visible_projects(
            user=request.user, is_active=filters.validated_data.get("is_active")
        )
        return _paginate(request, self, projects, ProjectSerializer)


class PendingTimesheetsView(ApiView):
    """GET /me/pending-timesheets/: the PM's Approvals page, paginated.

    SUBMITTED timesheets on the projects they manage, oldest first.
    """

    permission_classes = [IsProjectManager]

    @extend_schema(
        tags=[PROJECT_MANAGER_TAG],
        parameters=PAGE_PARAMETERS,
        responses={200: PaginatedTimesheetSerializer, **COMMON_ERRORS},
    )
    def get(self, request):
        return _paginate(request, self, list_pending_timesheets(manager=request.user))


class ProjectTimesheetsView(ApiView):
    """GET /projects/{id}/timesheets/?status=&week_start=: paginated."""

    permission_classes = [IsProjectManagerOrAdministrator]

    @extend_schema(
        tags=[PROJECT_MANAGER_TAG],
        parameters=[TimesheetFilterSerializer, *PAGE_PARAMETERS],
        responses={
            200: PaginatedTimesheetSerializer,
            400: INVALID_INPUT,
            404: NOT_FOUND,
            **COMMON_ERRORS,
        },
    )
    def get(self, request, project_id: int):
        project = get_project_for_user(user=request.user, project_id=project_id)
        filters = TimesheetFilterSerializer(data=request.query_params)
        filters.is_valid(raise_exception=True)
        timesheets = list_project_timesheets(
            user=request.user,
            project=project,
            status=filters.validated_data.get("status"),
            week_start=filters.validated_data.get("week_start"),
        )
        return _paginate(request, self, timesheets)


class TimesheetApproveView(ApiView):
    """POST /timesheets/{id}/approve/: the project's PM approves a SUBMITTED one."""

    permission_classes = [IsProjectManager]

    @extend_schema(
        tags=[PROJECT_MANAGER_TAG],
        request=None,
        responses={
            200: TimesheetSerializer,
            404: NOT_FOUND,
            409: CONFLICT,
            **COMMON_ERRORS,
        },
    )
    def post(self, request, timesheet_id: int):
        timesheet = get_timesheet_for_user(user=request.user, timesheet_id=timesheet_id)
        timesheet = services.approve_timesheet(
            actor=request.user, timesheet=timesheet, channel=CHANNEL
        )
        return Response(_serialize_timesheet(request, timesheet))


class TimesheetRejectView(ApiView):
    """POST /timesheets/{id}/reject/: reject a SUBMITTED timesheet with a reason."""

    permission_classes = [IsProjectManager]

    @extend_schema(
        tags=[PROJECT_MANAGER_TAG],
        request=RejectionSerializer,
        responses={
            200: TimesheetSerializer,
            400: INVALID_INPUT,
            404: NOT_FOUND,
            409: CONFLICT,
            **COMMON_ERRORS,
        },
    )
    def post(self, request, timesheet_id: int):
        timesheet = get_timesheet_for_user(user=request.user, timesheet_id=timesheet_id)
        serializer = RejectionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        timesheet = services.reject_timesheet(
            actor=request.user,
            timesheet=timesheet,
            reason=serializer.validated_data["reason"],
            channel=CHANNEL,
        )
        return Response(_serialize_timesheet(request, timesheet))
