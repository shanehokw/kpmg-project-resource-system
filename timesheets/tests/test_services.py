"""Timesheet business rules (PLAN.md tests 1, 2 and 4)."""

import datetime

import pytest

from audit.models import AuditChannel, AuditEvent, AuditEventType
from core.exceptions import (
    Conflict,
    ErrorCode,
    InvalidTransition,
    NotAllowed,
    RuleViolation,
)
from timesheets.durations import MINUTES_PER_HOUR
from timesheets.models import TimesheetStatus
from timesheets.services import (
    EntryInput,
    approve_timesheet,
    create_timesheet,
    delete_timesheet,
    reject_timesheet,
    submit_timesheet,
    update_timesheet,
)
from timesheets.weeks import get_current_week_start

EIGHT_HOURS = 8 * MINUTES_PER_HOUR
TEN_HOURS = 10 * MINUTES_PER_HOUR
SIXTEEN_HOURS = 16 * MINUTES_PER_HOUR
CHANNEL = AuditChannel.UI


def make_entries(week_start: datetime.date, *minutes: int) -> list[EntryInput]:
    """One entry per day from Monday, with the given minutes."""
    return [
        EntryInput(date=week_start + datetime.timedelta(days=offset), minutes=amount)
        for offset, amount in enumerate(minutes)
    ]


@pytest.fixture
def submitted_timesheet(consultant, project, assignment, last_week_start):
    return create_timesheet(
        actor=consultant,
        project=project,
        week_start=last_week_start,
        entries=make_entries(last_week_start, EIGHT_HOURS, EIGHT_HOURS),
        submit=True,
        channel=CHANNEL,
    )


def list_event_types(timesheet) -> list[str]:
    return list(
        AuditEvent.objects.filter(entity_id=str(timesheet.pk))
        .order_by("pk")
        .values_list("event_type", flat=True)
    )


# Test 1: submission requires an assignment covering every date


@pytest.mark.django_db
def test_create_timesheet_unassigned_project_raises(
    other_consultant, project, assignment, last_week_start
):
    with pytest.raises(RuleViolation, match="not assigned"):
        create_timesheet(
            actor=other_consultant,
            project=project,
            week_start=last_week_start,
            entries=make_entries(last_week_start, EIGHT_HOURS),
            channel=CHANNEL,
        )


@pytest.mark.django_db
def test_create_timesheet_date_after_assignment_ended_raises(
    consultant, project, assignment, last_week_start
):
    assignment.end_date = last_week_start  # Monday only
    assignment.save()

    with pytest.raises(RuleViolation, match="not assigned"):
        create_timesheet(
            actor=consultant,
            project=project,
            week_start=last_week_start,
            entries=make_entries(last_week_start, EIGHT_HOURS, EIGHT_HOURS),
            channel=CHANNEL,
        )


@pytest.mark.django_db
def test_create_timesheet_future_week_raises(consultant, project, assignment):
    next_week_start = get_current_week_start() + datetime.timedelta(weeks=1)

    with pytest.raises(RuleViolation, match="current or past weeks"):
        create_timesheet(
            actor=consultant,
            project=project,
            week_start=next_week_start,
            entries=make_entries(next_week_start, EIGHT_HOURS),
            channel=CHANNEL,
        )


# Test 2: one consultant's daily total across projects is at most 24 hours


@pytest.mark.django_db
def test_create_timesheet_over_daily_cap_across_projects_raises(
    consultant,
    project,
    other_project,
    assignment,
    other_assignment,
    last_week_start,
):
    create_timesheet(
        actor=consultant,
        project=project,
        week_start=last_week_start,
        entries=make_entries(last_week_start, SIXTEEN_HOURS),
        channel=CHANNEL,
    )

    with pytest.raises(RuleViolation, match="26h") as error:
        create_timesheet(
            actor=consultant,
            project=other_project,
            week_start=last_week_start,
            entries=make_entries(last_week_start, TEN_HOURS),
            channel=CHANNEL,
        )

    assert error.value.details == {"date": last_week_start.isoformat()}


@pytest.mark.django_db
def test_update_timesheet_own_entries_do_not_count_twice(
    consultant, project, assignment, last_week_start
):
    timesheet = create_timesheet(
        actor=consultant,
        project=project,
        week_start=last_week_start,
        entries=make_entries(last_week_start, SIXTEEN_HOURS),
        channel=CHANNEL,
    )

    update_timesheet(
        actor=consultant,
        timesheet=timesheet,
        entries=make_entries(last_week_start, TEN_HOURS),
        channel=CHANNEL,
    )

    assert timesheet.entries.get().duration_minutes == TEN_HOURS


# Test 4: decisions follow the status rules and are audited


@pytest.mark.django_db
def test_approve_draft_timesheet_raises_invalid_transition(
    consultant, manager, project, assignment, last_week_start
):
    draft = create_timesheet(
        actor=consultant,
        project=project,
        week_start=last_week_start,
        entries=make_entries(last_week_start, EIGHT_HOURS),
        channel=CHANNEL,
    )

    with pytest.raises(InvalidTransition) as error:
        approve_timesheet(actor=manager, timesheet=draft, channel=CHANNEL)

    assert error.value.details == {"status": TimesheetStatus.DRAFT}


@pytest.mark.django_db
@pytest.mark.parametrize("reason", ["", "   "])
def test_reject_without_reason_raises(manager, submitted_timesheet, reason):
    with pytest.raises(RuleViolation) as error:
        reject_timesheet(
            actor=manager, timesheet=submitted_timesheet, reason=reason, channel=CHANNEL
        )

    assert error.value.field == "reason"


@pytest.mark.django_db
def test_other_manager_cannot_approve(other_manager, submitted_timesheet):
    with pytest.raises(NotAllowed):
        approve_timesheet(
            actor=other_manager, timesheet=submitted_timesheet, channel=CHANNEL
        )


@pytest.mark.django_db
def test_consultant_cannot_approve_own_timesheet(consultant, submitted_timesheet):
    with pytest.raises(NotAllowed):
        approve_timesheet(
            actor=consultant, timesheet=submitted_timesheet, channel=CHANNEL
        )


@pytest.mark.django_db
def test_second_decision_on_same_timesheet_raises(manager, submitted_timesheet):
    approve_timesheet(actor=manager, timesheet=submitted_timesheet, channel=CHANNEL)

    with pytest.raises(InvalidTransition):
        reject_timesheet(
            actor=manager,
            timesheet=submitted_timesheet,
            reason="Too late",
            channel=CHANNEL,
        )


@pytest.mark.django_db
def test_reject_resubmit_approve_records_full_audit_trail(
    consultant, manager, submitted_timesheet
):
    reject_timesheet(
        actor=manager,
        timesheet=submitted_timesheet,
        reason="Missing Friday",
        channel=CHANNEL,
    )
    submit_timesheet(actor=consultant, timesheet=submitted_timesheet, channel=CHANNEL)
    approved = approve_timesheet(
        actor=manager, timesheet=submitted_timesheet, channel=CHANNEL
    )

    assert approved.status == TimesheetStatus.APPROVED
    assert approved.decided_by == manager
    assert approved.rejection_reason == ""
    assert list_event_types(approved) == [
        AuditEventType.TIMESHEET_CREATED,
        AuditEventType.TIMESHEET_SUBMITTED,
        AuditEventType.TIMESHEET_REJECTED,
        AuditEventType.TIMESHEET_SUBMITTED,
        AuditEventType.TIMESHEET_APPROVED,
    ]


@pytest.mark.django_db
def test_update_approved_timesheet_raises(consultant, manager, submitted_timesheet):
    approve_timesheet(actor=manager, timesheet=submitted_timesheet, channel=CHANNEL)

    with pytest.raises(InvalidTransition):
        update_timesheet(
            actor=consultant,
            timesheet=submitted_timesheet,
            entries=make_entries(submitted_timesheet.week_start, EIGHT_HOURS),
            channel=CHANNEL,
        )


@pytest.mark.django_db
def test_create_duplicate_week_raises_conflict_with_existing_id(
    consultant, project, submitted_timesheet
):
    with pytest.raises(Conflict) as error:
        create_timesheet(
            actor=consultant,
            project=project,
            week_start=submitted_timesheet.week_start,
            entries=make_entries(submitted_timesheet.week_start, EIGHT_HOURS),
            channel=CHANNEL,
        )

    assert error.value.code == ErrorCode.DUPLICATE_TIMESHEET
    assert error.value.details == {
        "existing_id": submitted_timesheet.pk,
        "status": TimesheetStatus.SUBMITTED,
    }


@pytest.mark.django_db
def test_delete_submitted_timesheet_raises(consultant, submitted_timesheet):
    with pytest.raises(InvalidTransition):
        delete_timesheet(
            actor=consultant, timesheet=submitted_timesheet, channel=CHANNEL
        )
