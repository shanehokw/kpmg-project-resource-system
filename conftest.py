"""Shared pytest fixtures: one person per role and two projects with assignments.

Dates are relative to today so the "current or past week" rule always holds.
"""

import datetime

import pytest

from accounts.models import User, UserRole
from projects.models import Project, ProjectAssignment
from timesheets.weeks import get_current_week_start

DAYS_OF_PROJECT_HISTORY = 365


@pytest.fixture
def last_week_start() -> datetime.date:
    return get_current_week_start() - datetime.timedelta(weeks=1)


@pytest.fixture
def project_start(last_week_start) -> datetime.date:
    return last_week_start - datetime.timedelta(days=DAYS_OF_PROJECT_HISTORY)


@pytest.fixture
def administrator(db) -> User:
    return User.objects.create_user(username="admin.alex", role=UserRole.ADMIN)


@pytest.fixture
def manager(db) -> User:
    return User.objects.create_user(username="pm.priya", role=UserRole.PM)


@pytest.fixture
def other_manager(db) -> User:
    return User.objects.create_user(username="pm.bob", role=UserRole.PM)


@pytest.fixture
def consultant(db) -> User:
    return User.objects.create_user(
        username="consultant.chen", role=UserRole.CONSULTANT
    )


@pytest.fixture
def other_consultant(db) -> User:
    return User.objects.create_user(
        username="consultant.dana", role=UserRole.CONSULTANT
    )


@pytest.fixture
def project(manager, project_start) -> Project:
    return Project.objects.create(
        code="ALPHA",
        name="Alpha rollout",
        client="Client A",
        manager=manager,
        start_date=project_start,
    )


@pytest.fixture
def other_project(other_manager, project_start) -> Project:
    return Project.objects.create(
        code="BETA",
        name="Beta review",
        client="Client B",
        manager=other_manager,
        start_date=project_start,
    )


@pytest.fixture
def assignment(project, consultant, manager, project_start) -> ProjectAssignment:
    return ProjectAssignment.objects.create(
        project=project,
        consultant=consultant,
        start_date=project_start,
        assigned_by=manager,
    )


@pytest.fixture
def other_assignment(
    other_project, consultant, other_manager, project_start
) -> ProjectAssignment:
    return ProjectAssignment.objects.create(
        project=other_project,
        consultant=consultant,
        start_date=project_start,
        assigned_by=other_manager,
    )
