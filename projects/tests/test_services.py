import pytest

from audit.models import AuditChannel, AuditEvent, AuditEventType
from core.exceptions import Conflict, ErrorCode, NotAllowed, RuleViolation
from projects.selectors import list_assigned_projects
from projects.services import (
    assign_consultant,
    create_project,
    end_assignment,
    update_project,
)

CHANNEL = AuditChannel.UI


@pytest.mark.django_db
def test_create_project_with_consultant_as_manager_raises(
    administrator, consultant, project_start
):
    with pytest.raises(RuleViolation) as error:
        create_project(
            actor=administrator,
            code="GAMMA",
            name="Gamma",
            client="Client C",
            manager=consultant,
            start_date=project_start,
            channel=CHANNEL,
        )

    assert error.value.field == "manager"


@pytest.mark.django_db
def test_create_project_duplicate_code_raises_conflict(
    administrator, manager, project, project_start
):
    with pytest.raises(Conflict) as error:
        create_project(
            actor=administrator,
            code=project.code,
            name="Another",
            client="Client C",
            manager=manager,
            start_date=project_start,
            channel=CHANNEL,
        )

    assert error.value.code == ErrorCode.DUPLICATE_PROJECT_CODE


@pytest.mark.django_db
def test_manager_cannot_create_project(manager, project_start):
    with pytest.raises(NotAllowed):
        create_project(
            actor=manager,
            code="GAMMA",
            name="Gamma",
            client="Client C",
            manager=manager,
            start_date=project_start,
            channel=CHANNEL,
        )


@pytest.mark.django_db
def test_other_manager_cannot_assign_on_project(
    other_manager, consultant, project, project_start
):
    with pytest.raises(NotAllowed):
        assign_consultant(
            actor=other_manager,
            project=project,
            consultant=consultant,
            start_date=project_start,
            channel=CHANNEL,
        )


@pytest.mark.django_db
def test_assign_to_inactive_project_raises(
    administrator, manager, consultant, project, project_start
):
    update_project(
        actor=administrator,
        project=project,
        changes={"is_active": False},
        channel=CHANNEL,
    )
    project.refresh_from_db()

    with pytest.raises(RuleViolation, match="inactive"):
        assign_consultant(
            actor=manager,
            project=project,
            consultant=consultant,
            start_date=project_start,
            channel=CHANNEL,
        )


@pytest.mark.django_db
def test_assign_then_end_assignment_updates_projects_and_audit(
    manager, consultant, project, project_start, last_week_start
):
    assignment = assign_consultant(
        actor=manager,
        project=project,
        consultant=consultant,
        start_date=project_start,
        channel=CHANNEL,
    )
    assert list(list_assigned_projects(consultant=consultant)) == [project]

    end_assignment(
        actor=manager, assignment=assignment, end_date=last_week_start, channel=CHANNEL
    )

    assert not list_assigned_projects(consultant=consultant).exists()
    assert list(
        AuditEvent.objects.order_by("pk").values_list("event_type", flat=True)
    ) == [AuditEventType.ASSIGNMENT_ADDED, AuditEventType.ASSIGNMENT_ENDED]
