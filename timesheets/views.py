"""Template views for timesheets (ADR 0001).

Each view parses input, calls a service or selector and renders a page.

NotFound and NotAllowed from selectors and services become 404 and 403 in
`core.middleware`. Every other domain error is shown on the page.
"""

from django.contrib import messages
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from accounts.models import UserRole
from audit.models import AuditChannel, AuditEntityType
from audit.selectors import list_entity_events
from core.exceptions import Conflict, DomainError, ErrorCode
from core.views import paginate, role_required, show_error
from projects.selectors import list_assigned_projects
from timesheets import services
from timesheets.forms import (
    DURATION_HELP_TEXT,
    RejectionForm,
    WeekChoiceForm,
    WeekEntriesForm,
    build_initial_entries,
)
from timesheets.models import Timesheet, TimesheetStatus
from timesheets.selectors import (
    find_timesheet_for_week,
    get_timesheet_for_user,
    list_consultant_timesheets,
    list_pending_timesheets,
)
from timesheets.weeks import get_current_week_start

CHANNEL = AuditChannel.UI
ACTION_FIELD = "action"
ACTION_SUBMIT = "submit"
DETAIL_URL = "timesheets:detail"
EDIT_URL = "timesheets:edit"

MESSAGE_SAVED = "Timesheet saved as a draft."
MESSAGE_SUBMITTED = "Timesheet submitted to {manager} for approval."
MESSAGE_ALREADY_EXISTS = "You already have a timesheet for this project and week."
MESSAGE_NOT_EDITABLE = "This timesheet can no longer be edited."
MESSAGE_DELETED = "Draft timesheet deleted."
MESSAGE_APPROVED = "Timesheet approved."
MESSAGE_REJECTED = "Timesheet rejected. The consultant can edit and resubmit it."
MESSAGE_NO_ASSIGNED_PROJECTS = (
    "You have no current assignments. Ask your Project Manager to assign you."
)


def _redirect_to_existing(request: HttpRequest, timesheet_id: int) -> HttpResponse:
    messages.info(request, MESSAGE_ALREADY_EXISTS)
    return redirect(EDIT_URL, timesheet_id=timesheet_id)


def _confirm_saved(request: HttpRequest, timesheet: Timesheet) -> None:
    if timesheet.status == TimesheetStatus.SUBMITTED:
        manager = timesheet.project.manager
        messages.success(
            request,
            MESSAGE_SUBMITTED.format(manager=manager.get_full_name() or manager),
        )
    else:
        messages.success(request, MESSAGE_SAVED)


def _render_grid(
    request: HttpRequest,
    *,
    form: WeekEntriesForm,
    project,
    week_start,
    timesheet: Timesheet | None = None,
) -> HttpResponse:
    return render(
        request,
        "timesheets/grid.html",
        {
            "form": form,
            "project": project,
            "week_start": week_start,
            "timesheet": timesheet,
            "duration_help_text": DURATION_HELP_TEXT,
        },
    )


# Consultant


@role_required(UserRole.CONSULTANT)
def show_dashboard(request: HttpRequest) -> HttpResponse:
    """Assigned projects and the consultant's own timesheets, newest week first."""
    return render(
        request,
        "timesheets/dashboard.html",
        {
            "assigned_projects": list_assigned_projects(consultant=request.user),
            "current_week_start": get_current_week_start(),
            "page": paginate(
                request, list_consultant_timesheets(consultant=request.user)
            ),
        },
    )


@role_required(UserRole.CONSULTANT)
def record_timesheet(request: HttpRequest) -> HttpResponse:
    """Choose a project and week, then fill in the weekly grid.

    The choice travels in the query string, so the grid's URL can be
    bookmarked and the dashboard can link straight to it.
    """
    projects = list_assigned_projects(consultant=request.user)
    choice_form = WeekChoiceForm(request.GET or None, projects=projects)
    if not choice_form.is_valid():
        if not projects.exists():
            messages.warning(request, MESSAGE_NO_ASSIGNED_PROJECTS)
        return render(request, "timesheets/choose_week.html", {"form": choice_form})

    project = choice_form.cleaned_data["project"]
    week_start = choice_form.cleaned_data["week"]
    existing = find_timesheet_for_week(
        consultant=request.user, project=project, week_start=week_start
    )
    if existing:
        return _redirect_to_existing(request, existing.pk)

    form = WeekEntriesForm(request.POST or None, week_start=week_start)
    if request.method == "POST" and form.is_valid():
        try:
            timesheet = services.create_timesheet(
                actor=request.user,
                project=project,
                week_start=week_start,
                entries=form.list_entries(),
                submit=request.POST.get(ACTION_FIELD) == ACTION_SUBMIT,
                channel=CHANNEL,
            )
        except Conflict as error:
            if error.code != ErrorCode.DUPLICATE_TIMESHEET:
                raise
            existing = find_timesheet_for_week(
                consultant=request.user, project=project, week_start=week_start
            )
            return _redirect_to_existing(request, existing.pk)
        except DomainError as error:
            form.add_service_error(error)
        else:
            _confirm_saved(request, timesheet)
            return redirect(DETAIL_URL, timesheet_id=timesheet.pk)

    return _render_grid(request, form=form, project=project, week_start=week_start)


@role_required(UserRole.CONSULTANT)
def edit_timesheet(request: HttpRequest, timesheet_id: int) -> HttpResponse:
    """Change a DRAFT or REJECTED timesheet's entries, and optionally submit it."""
    timesheet = get_timesheet_for_user(user=request.user, timesheet_id=timesheet_id)
    if not services.can_edit_timesheet(request.user, timesheet):
        messages.info(request, MESSAGE_NOT_EDITABLE)
        return redirect(DETAIL_URL, timesheet_id=timesheet.pk)

    form = WeekEntriesForm(
        request.POST or None,
        week_start=timesheet.week_start,
        initial=build_initial_entries(
            list(timesheet.entries.all()), timesheet.week_start
        ),
    )
    if request.method == "POST" and form.is_valid():
        try:
            timesheet = services.update_timesheet(
                actor=request.user,
                timesheet=timesheet,
                entries=form.list_entries(),
                submit=request.POST.get(ACTION_FIELD) == ACTION_SUBMIT,
                channel=CHANNEL,
            )
        except DomainError as error:
            form.add_service_error(error)
        else:
            _confirm_saved(request, timesheet)
            return redirect(DETAIL_URL, timesheet_id=timesheet.pk)

    return _render_grid(
        request,
        form=form,
        project=timesheet.project,
        week_start=timesheet.week_start,
        timesheet=timesheet,
    )


@require_POST
@role_required(UserRole.CONSULTANT)
def submit_timesheet(request: HttpRequest, timesheet_id: int) -> HttpResponse:
    timesheet = get_timesheet_for_user(user=request.user, timesheet_id=timesheet_id)
    try:
        timesheet = services.submit_timesheet(
            actor=request.user, timesheet=timesheet, channel=CHANNEL
        )
    except DomainError as error:
        show_error(request, error)
    else:
        _confirm_saved(request, timesheet)
    return redirect(DETAIL_URL, timesheet_id=timesheet.pk)


@require_POST
@role_required(UserRole.CONSULTANT)
def delete_timesheet(request: HttpRequest, timesheet_id: int) -> HttpResponse:
    timesheet = get_timesheet_for_user(user=request.user, timesheet_id=timesheet_id)
    try:
        services.delete_timesheet(
            actor=request.user, timesheet=timesheet, channel=CHANNEL
        )
    except DomainError as error:
        show_error(request, error)
        return redirect(DETAIL_URL, timesheet_id=timesheet.pk)
    messages.success(request, MESSAGE_DELETED)
    return redirect("timesheets:dashboard")


# Every role, scoped by visible_to(user)


def _render_detail(
    request: HttpRequest,
    timesheet: Timesheet,
    *,
    rejection_form: RejectionForm | None = None,
) -> HttpResponse:
    user = request.user
    return render(
        request,
        "timesheets/detail.html",
        {
            "timesheet": timesheet,
            "entries": timesheet.entries.all(),
            "events": list_entity_events(
                entity_type=AuditEntityType.TIMESHEET, entity_id=timesheet.pk
            ),
            "can_edit": services.can_edit_timesheet(user, timesheet),
            "can_delete": services.can_delete_timesheet(user, timesheet),
            "can_decide": services.can_decide_timesheet(user, timesheet),
            "rejection_form": rejection_form or RejectionForm(),
        },
    )


def show_timesheet(request: HttpRequest, timesheet_id: int) -> HttpResponse:
    """Entries, totals, status history and the actions this user may take."""
    timesheet = get_timesheet_for_user(user=request.user, timesheet_id=timesheet_id)
    return _render_detail(request, timesheet)


# Project Manager


@role_required(UserRole.PM)
def list_pending(request: HttpRequest) -> HttpResponse:
    """Submitted timesheets on the PM's projects, oldest submission first."""
    return render(
        request,
        "timesheets/pending.html",
        {"page": paginate(request, list_pending_timesheets(manager=request.user))},
    )


@require_POST
@role_required(UserRole.PM)
def approve_timesheet(request: HttpRequest, timesheet_id: int) -> HttpResponse:
    timesheet = get_timesheet_for_user(user=request.user, timesheet_id=timesheet_id)
    try:
        services.approve_timesheet(
            actor=request.user, timesheet=timesheet, channel=CHANNEL
        )
    except DomainError as error:
        show_error(request, error)
        return redirect(DETAIL_URL, timesheet_id=timesheet.pk)
    messages.success(request, MESSAGE_APPROVED)
    return redirect("timesheets:pending")


@require_POST
@role_required(UserRole.PM)
def reject_timesheet(request: HttpRequest, timesheet_id: int) -> HttpResponse:
    timesheet = get_timesheet_for_user(user=request.user, timesheet_id=timesheet_id)
    form = RejectionForm(request.POST)
    if form.is_valid():
        try:
            services.reject_timesheet(
                actor=request.user,
                timesheet=timesheet,
                reason=form.cleaned_data["reason"],
                channel=CHANNEL,
            )
        except DomainError as error:
            show_error(request, error)
            return redirect(DETAIL_URL, timesheet_id=timesheet.pk)
        messages.success(request, MESSAGE_REJECTED)
        return redirect("timesheets:pending")
    return _render_detail(request, timesheet, rejection_form=form)
