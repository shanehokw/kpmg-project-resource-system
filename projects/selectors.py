"""Reads of projects and assignments shared by the template UI and the API.

Every lookup goes through `visible_to(user)`, so a record outside the user's
scope is reported as not found (ADR 0006).
"""

import datetime

from django.db.models import Q
from django.utils import timezone

from accounts.models import User
from core.exceptions import NotFound
from projects.models import Project, ProjectAssignment, ProjectQuerySet

MESSAGE_PROJECT_NOT_FOUND = "Project not found."


def list_visible_projects(*, user: User) -> ProjectQuerySet:
    return Project.objects.visible_to(user).select_related("manager")


def get_project_for_user(*, user: User, project_id: int) -> Project:
    """Return the project if the user may see it; raise NotFound otherwise."""
    try:
        return list_visible_projects(user=user).get(pk=project_id)
    except Project.DoesNotExist as error:
        raise NotFound(MESSAGE_PROJECT_NOT_FOUND) from error


def list_assigned_projects(
    *, consultant: User, on_date: datetime.date | None = None
) -> ProjectQuerySet:
    """Active projects with a current or upcoming assignment for the consultant.

    An assignment counts until its end date has passed. `on_date` defaults to
    today in the configured time zone.
    """
    today = on_date or timezone.localdate()
    current_assignments = ProjectAssignment.objects.filter(
        consultant=consultant
    ).filter(Q(end_date__isnull=True) | Q(end_date__gte=today))
    return (
        Project.objects.visible_to(consultant)
        .filter(is_active=True, assignments__in=current_assignments)
        .select_related("manager")
        .distinct()
    )
