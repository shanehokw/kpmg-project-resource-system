"""Reads of timesheets shared by the template UI and the API.

Every lookup goes through `visible_to(user)`, so a timesheet outside the
user's scope is reported as not found (ADR 0006).
"""

import datetime

from django.db.models import Sum

from accounts.models import User
from core.exceptions import NotFound
from projects.models import Project
from timesheets.models import Timesheet, TimesheetQuerySet, TimesheetStatus

MESSAGE_TIMESHEET_NOT_FOUND = "Timesheet not found."


def list_visible_timesheets(*, user: User) -> TimesheetQuerySet:
    """Timesheets the user may see, each with `total_minutes` across its entries."""
    return (
        Timesheet.objects.visible_to(user)
        .select_related("consultant", "project", "project__manager", "decided_by")
        .prefetch_related("entries")
        .annotate(total_minutes=Sum("entries__duration_minutes"))
        # Meta.ordering does not apply to aggregate queries, so order explicitly.
        .order_by("-week_start", "project__code", "pk")
    )


def get_timesheet_for_user(*, user: User, timesheet_id: int) -> Timesheet:
    """Return the timesheet if the user may see it; raise NotFound otherwise."""
    try:
        return list_visible_timesheets(user=user).get(pk=timesheet_id)
    except Timesheet.DoesNotExist as error:
        raise NotFound(MESSAGE_TIMESHEET_NOT_FOUND) from error


def list_pending_timesheets(*, manager: User) -> TimesheetQuerySet:
    """Submitted timesheets awaiting this PM's decision, oldest first."""
    return (
        list_visible_timesheets(user=manager)
        .filter(project__manager=manager, status=TimesheetStatus.SUBMITTED)
        .order_by("submitted_at", "pk")
    )


def list_project_timesheets(
    *,
    user: User,
    project: Project,
    status: TimesheetStatus | None = None,
    week_start: datetime.date | None = None,
) -> TimesheetQuerySet:
    """Timesheets on one project that the user may see, optionally filtered."""
    timesheets = list_visible_timesheets(user=user).filter(project=project)
    if status:
        timesheets = timesheets.filter(status=status)
    if week_start:
        timesheets = timesheets.filter(week_start=week_start)
    return timesheets


def list_consultant_timesheets(
    *, consultant: User, status: TimesheetStatus | None = None
) -> TimesheetQuerySet:
    """The consultant's own timesheets, newest week first."""
    timesheets = list_visible_timesheets(user=consultant).filter(consultant=consultant)
    if status:
        timesheets = timesheets.filter(status=status)
    return timesheets


def find_timesheet_for_week(
    *, consultant: User, project: Project, week_start: datetime.date
) -> Timesheet | None:
    """The consultant's timesheet for one project and week, if it exists."""
    return (
        list_visible_timesheets(user=consultant)
        .filter(consultant=consultant, project=project, week_start=week_start)
        .first()
    )
