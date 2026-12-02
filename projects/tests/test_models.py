import datetime

import pytest
from django.db import IntegrityError

from accounts.models import User, UserRole
from projects.models import Project, ProjectAssignment

PROJECT_START = datetime.date(2026, 11, 2)


@pytest.fixture
def manager():
    return User.objects.create_user(username="pm", role=UserRole.PM)


@pytest.fixture
def consultant():
    return User.objects.create_user(username="consultant", role=UserRole.CONSULTANT)


@pytest.fixture
def project(manager):
    return Project.objects.create(
        code="ALPHA",
        name="Alpha rollout",
        client="Client A",
        manager=manager,
        start_date=PROJECT_START,
    )


@pytest.mark.django_db
def test_project_code_duplicate_rejected_by_database(project, manager):
    with pytest.raises(IntegrityError):
        Project.objects.create(
            code=project.code,
            name="Another",
            client="Client B",
            manager=manager,
            start_date=PROJECT_START,
        )


@pytest.mark.django_db
def test_assignment_same_consultant_twice_rejected_by_database(
    project, consultant, manager
):
    ProjectAssignment.objects.create(
        project=project,
        consultant=consultant,
        start_date=PROJECT_START,
        assigned_by=manager,
    )

    with pytest.raises(IntegrityError):
        ProjectAssignment.objects.create(
            project=project,
            consultant=consultant,
            start_date=PROJECT_START,
            assigned_by=manager,
        )
