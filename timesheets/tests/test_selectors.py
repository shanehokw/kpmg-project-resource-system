"""Record scoping through visible_to(user) (ADR 0006)."""

import pytest

from audit.models import AuditChannel
from core.exceptions import NotFound
from projects.models import ProjectAssignment
from timesheets.selectors import (
    get_timesheet_for_user,
    list_pending_timesheets,
    list_visible_timesheets,
)
from timesheets.services import EntryInput, create_timesheet

EIGHT_HOURS = 480


@pytest.fixture
def timesheets_on_both_projects(
    consultant,
    other_consultant,
    project,
    other_project,
    manager,
    project_start,
    last_week_start,
):
    """Chen submits on ALPHA (Priya's); Dana submits on BETA (Bob's)."""
    ProjectAssignment.objects.create(
        project=project,
        consultant=consultant,
        start_date=project_start,
        assigned_by=manager,
    )
    ProjectAssignment.objects.create(
        project=other_project,
        consultant=other_consultant,
        start_date=project_start,
        assigned_by=manager,
    )
    entries = [EntryInput(date=last_week_start, minutes=EIGHT_HOURS)]
    alpha = create_timesheet(
        actor=consultant,
        project=project,
        week_start=last_week_start,
        entries=entries,
        submit=True,
        channel=AuditChannel.UI,
    )
    beta = create_timesheet(
        actor=other_consultant,
        project=other_project,
        week_start=last_week_start,
        entries=entries,
        submit=True,
        channel=AuditChannel.UI,
    )
    return alpha, beta


@pytest.mark.django_db
def test_each_role_sees_only_its_timesheets(
    administrator, manager, consultant, timesheets_on_both_projects
):
    alpha, beta = timesheets_on_both_projects

    assert set(list_visible_timesheets(user=administrator)) == {alpha, beta}
    assert list(list_visible_timesheets(user=manager)) == [alpha]
    assert list(list_visible_timesheets(user=consultant)) == [alpha]
    assert list(list_pending_timesheets(manager=manager)) == [alpha]


@pytest.mark.django_db
def test_get_timesheet_outside_scope_raises_not_found(
    consultant, other_manager, timesheets_on_both_projects
):
    alpha, beta = timesheets_on_both_projects

    with pytest.raises(NotFound):
        get_timesheet_for_user(user=consultant, timesheet_id=beta.pk)
    with pytest.raises(NotFound):
        get_timesheet_for_user(user=other_manager, timesheet_id=alpha.pk)


@pytest.mark.django_db
def test_inactive_user_sees_nothing(consultant, timesheets_on_both_projects):
    consultant.is_active = False
    consultant.save()

    assert not list_visible_timesheets(user=consultant).exists()
