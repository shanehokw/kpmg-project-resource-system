"""Timesheet pages: role gates, scoping (PLAN.md test 6) and the weekly grid."""

import datetime
from http import HTTPStatus

import pytest
from django.urls import reverse

from audit.models import AuditChannel, AuditEvent, AuditEventType
from timesheets.durations import DURATION_TEXT_MAX_LENGTH
from timesheets.models import Timesheet, TimesheetStatus
from timesheets.services import EntryInput, create_timesheet, submit_timesheet

EIGHT_HOURS = 480
SIXTEEN_HOURS = 960


@pytest.fixture
def draft(consultant, project, assignment, last_week_start) -> Timesheet:
    return create_timesheet(
        actor=consultant,
        project=project,
        week_start=last_week_start,
        entries=[EntryInput(date=last_week_start, minutes=EIGHT_HOURS)],
        channel=AuditChannel.UI,
    )


@pytest.fixture
def submitted(draft, consultant) -> Timesheet:
    return submit_timesheet(actor=consultant, timesheet=draft, channel=AuditChannel.UI)


def grid_url(project, week_start: datetime.date) -> str:
    return f"{reverse('timesheets:new')}?project={project.pk}&week={week_start}"


def grid_data(*durations: str, action: str = "save") -> dict[str, str]:
    """POST data for the weekly grid, Monday first; missing days stay blank."""
    data = {"action": action}
    for index, duration in enumerate(durations):
        data[f"duration_{index}"] = duration
    return data


@pytest.mark.django_db
def test_anonymous_user_is_redirected_to_login(client):
    response = client.get(reverse("timesheets:dashboard"))

    assert response.status_code == HTTPStatus.FOUND
    assert response.url.startswith(reverse("login"))


# Test 6: records outside the user's scope are not found


@pytest.mark.django_db
def test_consultant_opening_other_consultants_timesheet_gets_404(
    client, other_consultant, draft
):
    client.force_login(other_consultant)

    response = client.get(reverse("timesheets:detail", args=[draft.pk]))

    assert response.status_code == HTTPStatus.NOT_FOUND


@pytest.mark.django_db
def test_other_manager_opening_timesheet_gets_404(client, other_manager, submitted):
    client.force_login(other_manager)

    response = client.get(reverse("timesheets:detail", args=[submitted.pk]))

    assert response.status_code == HTTPStatus.NOT_FOUND


@pytest.mark.django_db
def test_manager_opening_record_time_page_gets_403(client, manager):
    client.force_login(manager)

    response = client.get(reverse("timesheets:new"))

    assert response.status_code == HTTPStatus.FORBIDDEN


# The weekly grid


@pytest.mark.django_db
def test_grid_submit_creates_submitted_timesheet_with_ui_audit(
    client, consultant, project, assignment, last_week_start
):
    client.force_login(consultant)

    response = client.post(
        grid_url(project, last_week_start),
        grid_data("8h", "4h30m", "", "1d", action="submit"),
    )

    timesheet = Timesheet.objects.get(consultant=consultant)
    assert response.status_code == HTTPStatus.FOUND
    assert response.url == reverse("timesheets:detail", args=[timesheet.pk])
    assert timesheet.status == TimesheetStatus.SUBMITTED
    assert [e.duration_minutes for e in timesheet.entries.all()] == [480, 270, 480]
    assert set(AuditEvent.objects.values_list("channel", flat=True)) == {
        AuditChannel.UI
    }


@pytest.mark.django_db
@pytest.mark.parametrize(
    "duration",
    ["2.5", "abc", "25h", "1" * (DURATION_TEXT_MAX_LENGTH + 1) + "m"],
)
def test_grid_invalid_duration_shows_error_and_saves_nothing(
    client, consultant, project, assignment, last_week_start, duration
):
    client.force_login(consultant)

    response = client.post(grid_url(project, last_week_start), grid_data(duration))

    assert response.status_code == HTTPStatus.OK
    assert response.context["form"].errors["duration_0"]
    assert not Timesheet.objects.exists()


@pytest.mark.django_db
def test_grid_daily_cap_error_shows_on_that_day(
    client,
    consultant,
    project,
    other_project,
    assignment,
    other_assignment,
    last_week_start,
):
    create_timesheet(
        actor=consultant,
        project=other_project,
        week_start=last_week_start,
        entries=[EntryInput(date=last_week_start, minutes=SIXTEEN_HOURS)],
        channel=AuditChannel.UI,
    )
    client.force_login(consultant)

    response = client.post(grid_url(project, last_week_start), grid_data("10h"))

    assert response.status_code == HTTPStatus.OK
    assert "26h" in response.context["form"].errors["duration_0"][0]


@pytest.mark.django_db
def test_grid_for_existing_week_redirects_to_edit(client, consultant, draft):
    client.force_login(consultant)

    response = client.get(grid_url(draft.project, draft.week_start))

    assert response.status_code == HTTPStatus.FOUND
    assert response.url == reverse("timesheets:edit", args=[draft.pk])


@pytest.mark.django_db
def test_delete_draft_removes_it_and_records_event(client, consultant, draft):
    client.force_login(consultant)

    response = client.post(reverse("timesheets:delete", args=[draft.pk]))

    assert response.status_code == HTTPStatus.FOUND
    assert not Timesheet.objects.exists()
    assert AuditEvent.objects.filter(
        event_type=AuditEventType.TIMESHEET_DELETED, entity_id=str(draft.pk)
    ).exists()


# Decisions


@pytest.mark.django_db
def test_manager_approves_from_detail_page(client, manager, submitted):
    client.force_login(manager)

    response = client.post(reverse("timesheets:approve", args=[submitted.pk]))

    submitted.refresh_from_db()
    assert response.status_code == HTTPStatus.FOUND
    assert submitted.status == TimesheetStatus.APPROVED


@pytest.mark.django_db
def test_reject_without_reason_shows_form_error(client, manager, submitted):
    client.force_login(manager)

    response = client.post(
        reverse("timesheets:reject", args=[submitted.pk]), {"reason": "  "}
    )

    submitted.refresh_from_db()
    assert response.status_code == HTTPStatus.OK
    assert response.context["rejection_form"].errors["reason"]
    assert submitted.status == TimesheetStatus.SUBMITTED


@pytest.mark.django_db
def test_approving_a_draft_shows_message_and_keeps_status(client, manager, draft):
    client.force_login(manager)

    response = client.post(reverse("timesheets:approve", args=[draft.pk]), follow=True)

    draft.refresh_from_db()
    assert draft.status == TimesheetStatus.DRAFT
    assert "cannot be approved" in response.content.decode()
