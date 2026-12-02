"""Template views for projects and assignments (ADR 0001).

Each view parses input, calls a service or selector and renders a page.

NotFound and NotAllowed from selectors and services become 404 and 403 in
`core.middleware`. Every other domain error is shown on the page.
"""

from django.contrib import messages
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.models import UserRole
from audit.models import AuditChannel
from core.exceptions import DomainError
from core.views import add_error_to_form, paginate, role_required, show_error
from projects import services
from projects.forms import (
    AssignmentForm,
    EndAssignmentForm,
    NewProjectForm,
    ProjectForm,
    build_project_initial,
)
from projects.models import Project
from projects.selectors import (
    get_assignment_for_user,
    get_project_for_user,
    list_project_assignments,
    list_visible_projects,
)
from timesheets.forms import ProjectTimesheetFilterForm
from timesheets.selectors import list_project_timesheets

CHANNEL = AuditChannel.UI
DETAIL_URL = "projects:detail"

MESSAGE_PROJECT_CREATED = "Project {code} created."
MESSAGE_PROJECT_UPDATED = "Project {code} updated."
MESSAGE_ASSIGNED = "{consultant} assigned to {code}."
MESSAGE_ASSIGNMENT_ENDED = "{consultant}'s assignment ends on {end_date:%d %b %Y}."


def _describe_user(user) -> str:
    return user.get_full_name() or user.username


def _render_project(
    request: HttpRequest,
    project: Project,
    *,
    assignment_form: AssignmentForm | None = None,
) -> HttpResponse:
    """Project detail: assignments, filtered timesheets and the allowed actions."""
    filter_form = ProjectTimesheetFilterForm(request.GET or None)
    filters = filter_form.cleaned_data if filter_form.is_valid() else {}
    timesheets = list_project_timesheets(
        user=request.user,
        project=project,
        status=filters.get("status") or None,
        week_start=filters.get("week"),
    )
    can_manage = services.can_manage_project(request.user, project)
    return render(
        request,
        "projects/detail.html",
        {
            "project": project,
            "assignments": list_project_assignments(user=request.user, project=project),
            "filter_form": filter_form,
            "page": paginate(request, timesheets),
            "can_manage": can_manage,
            "can_edit_project": request.user.is_administrator,
            "assignment_form": assignment_form
            or (AssignmentForm(project=project) if can_manage else None),
            "today": timezone.localdate(),
        },
    )


@role_required(UserRole.ADMIN, UserRole.PM)
def list_projects(request: HttpRequest) -> HttpResponse:
    """Administrators see every project; a PM sees the projects they manage."""
    return render(
        request,
        "projects/list.html",
        {
            "page": paginate(request, list_visible_projects(user=request.user)),
            "can_create": request.user.is_administrator,
        },
    )


@role_required(UserRole.ADMIN, UserRole.PM)
def show_project(request: HttpRequest, project_id: int) -> HttpResponse:
    project = get_project_for_user(user=request.user, project_id=project_id)
    return _render_project(request, project)


@role_required(UserRole.ADMIN)
def create_project(request: HttpRequest) -> HttpResponse:
    form = NewProjectForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            project = services.create_project(
                actor=request.user,
                code=form.cleaned_data["code"],
                name=form.cleaned_data["name"],
                client=form.cleaned_data["client"],
                manager=form.cleaned_data["manager"],
                start_date=form.cleaned_data["start_date"],
                end_date=form.cleaned_data["end_date"],
                channel=CHANNEL,
            )
        except DomainError as error:
            add_error_to_form(form, error)
        else:
            messages.success(request, MESSAGE_PROJECT_CREATED.format(code=project.code))
            return redirect(DETAIL_URL, project_id=project.pk)
    return render(request, "projects/form.html", {"form": form, "project": None})


@role_required(UserRole.ADMIN)
def edit_project(request: HttpRequest, project_id: int) -> HttpResponse:
    """Change a project's details, manager or active flag. The code is fixed."""
    project = get_project_for_user(user=request.user, project_id=project_id)
    form = ProjectForm(request.POST or None, initial=build_project_initial(project))
    if request.method == "POST" and form.is_valid():
        try:
            project = services.update_project(
                actor=request.user,
                project=project,
                changes=form.cleaned_data,
                channel=CHANNEL,
            )
        except DomainError as error:
            add_error_to_form(form, error)
        else:
            messages.success(request, MESSAGE_PROJECT_UPDATED.format(code=project.code))
            return redirect(DETAIL_URL, project_id=project.pk)
    return render(request, "projects/form.html", {"form": form, "project": project})


@require_POST
@role_required(UserRole.ADMIN, UserRole.PM)
def add_assignment(request: HttpRequest, project_id: int) -> HttpResponse:
    project = get_project_for_user(user=request.user, project_id=project_id)
    form = AssignmentForm(request.POST, project=project)
    if form.is_valid():
        try:
            assignment = services.assign_consultant(
                actor=request.user,
                project=project,
                consultant=form.cleaned_data["consultant"],
                start_date=form.cleaned_data["start_date"],
                end_date=form.cleaned_data["end_date"],
                channel=CHANNEL,
            )
        except DomainError as error:
            add_error_to_form(form, error)
        else:
            messages.success(
                request,
                MESSAGE_ASSIGNED.format(
                    consultant=_describe_user(assignment.consultant), code=project.code
                ),
            )
            return redirect(DETAIL_URL, project_id=project.pk)
    return _render_project(request, project, assignment_form=form)


@require_POST
@role_required(UserRole.ADMIN, UserRole.PM)
def end_assignment(request: HttpRequest, assignment_id: int) -> HttpResponse:
    """Set an assignment's end date. The assignment and its history stay."""
    assignment = get_assignment_for_user(user=request.user, assignment_id=assignment_id)
    form = EndAssignmentForm(request.POST)
    if not form.is_valid():
        for errors in form.errors.values():
            messages.error(request, errors[0])
        return redirect(DETAIL_URL, project_id=assignment.project_id)
    try:
        assignment = services.end_assignment(
            actor=request.user,
            assignment=assignment,
            end_date=form.cleaned_data["end_date"],
            channel=CHANNEL,
        )
    except DomainError as error:
        show_error(request, error)
    else:
        messages.success(
            request,
            MESSAGE_ASSIGNMENT_ENDED.format(
                consultant=_describe_user(assignment.consultant),
                end_date=assignment.end_date,
            ),
        )
    return redirect(DETAIL_URL, project_id=assignment.project_id)
