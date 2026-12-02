"""Writes and business rules for timesheets (ADR 0001, docs/PLAN.md section 4).

Every function takes the acting user first, checks their rights itself, runs in
one transaction and records an audit event (ADR 0005).

Concurrency:
- Writes by one consultant lock that consultant's user row first, so two
  requests cannot both pass the daily 24-hour check for the same dates.
- Every status change locks the timesheet row, so two concurrent decisions
  cannot both succeed; the second sees the new status and gets a 409.
"""

import datetime
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from django.db import IntegrityError, transaction
from django.db.models import Sum
from django.utils import timezone

from accounts.models import User
from audit.models import AuditChannel, AuditEntityType, AuditEventType
from audit.services import record_event
from core.exceptions import (
    Conflict,
    ErrorCode,
    InvalidTransition,
    NotAllowed,
    RuleViolation,
)
from projects.models import Project, ProjectAssignment
from timesheets.durations import (
    MAX_MINUTES_PER_DAY,
    format_duration,
    validate_entry_minutes,
)
from timesheets.models import Timesheet, TimesheetEntry, TimesheetStatus
from timesheets.weeks import get_current_week_start, is_week_start, list_week_days

ALLOWED_TRANSITIONS: dict[TimesheetStatus, set[TimesheetStatus]] = {
    TimesheetStatus.DRAFT: {TimesheetStatus.SUBMITTED},
    TimesheetStatus.SUBMITTED: {TimesheetStatus.APPROVED, TimesheetStatus.REJECTED},
    TimesheetStatus.REJECTED: {TimesheetStatus.SUBMITTED},
    TimesheetStatus.APPROVED: set(),
}
EDITABLE_STATUSES = frozenset({TimesheetStatus.DRAFT, TimesheetStatus.REJECTED})

FIELD_ENTRIES = "entries"
FIELD_WEEK_START = "week_start"
FIELD_REASON = "reason"

MESSAGE_CONSULTANTS_ONLY = "Only an active Consultant can record timesheets."
MESSAGE_OWNER_ONLY = "Only the consultant who owns this timesheet can change it."
MESSAGE_MANAGER_ONLY = "Only this project's Project Manager can decide its timesheets."
MESSAGE_PROJECT_INACTIVE = "This project is inactive and accepts no new timesheets."
MESSAGE_NOT_A_MONDAY = "A week must start on a Monday."
MESSAGE_FUTURE_WEEK = "Timesheets can only be recorded for the current or past weeks."
MESSAGE_DUPLICATE_TIMESHEET = "A timesheet for this project and week already exists."
MESSAGE_DUPLICATE_DATE = "Each day can appear only once ({date})."
MESSAGE_DATE_OUTSIDE_WEEK = "{date} is not in the week starting {week_start}."
MESSAGE_DATE_OUTSIDE_PROJECT = "{date} is outside the project's dates."
MESSAGE_NOT_ASSIGNED = "You are not assigned to this project on {date}."
MESSAGE_DAILY_CAP = (
    "{date} would total {total} across all projects; the limit is 24 hours."
)
MESSAGE_NO_ENTRIES = "Add at least one day before submitting."
MESSAGE_NOT_EDITABLE = "A {status} timesheet cannot be edited."
MESSAGE_TRANSITION = "A {status} timesheet cannot be {action}."
MESSAGE_REASON_REQUIRED = "Give a reason for the rejection."

ACTION_SUBMITTED = "submitted"
ACTION_APPROVED = "approved"
ACTION_REJECTED = "rejected"
ACTION_DELETED = "deleted"


@dataclass(frozen=True)
class EntryInput:
    """One day's time as given by the UI or the API, already parsed to minutes."""

    date: datetime.date
    minutes: int
    note: str = ""


# Rights, also used by views to decide which actions to show


def is_timesheet_owner(user: User, timesheet: Timesheet) -> bool:
    return user.is_active and timesheet.consultant_id == user.pk


def can_edit_timesheet(user: User, timesheet: Timesheet) -> bool:
    """The owner can edit, submit or resubmit a DRAFT or REJECTED timesheet."""
    return is_timesheet_owner(user, timesheet) and timesheet.status in (
        EDITABLE_STATUSES
    )


def can_delete_timesheet(user: User, timesheet: Timesheet) -> bool:
    """The owner can delete a DRAFT timesheet, the only delete allowed (A16)."""
    return (
        is_timesheet_owner(user, timesheet)
        and timesheet.status == TimesheetStatus.DRAFT
    )


def can_decide_timesheet(user: User, timesheet: Timesheet) -> bool:
    """The project's current PM can approve or reject a SUBMITTED timesheet."""
    return (
        user.is_active
        and timesheet.project.manager_id == user.pk
        and timesheet.status == TimesheetStatus.SUBMITTED
    )


# Checks


def _require_consultant(actor: User) -> None:
    if not (actor.is_active and actor.is_consultant):
        raise NotAllowed(MESSAGE_CONSULTANTS_ONLY)


def _require_owner(actor: User, timesheet: Timesheet) -> None:
    if not is_timesheet_owner(actor, timesheet):
        raise NotAllowed(MESSAGE_OWNER_ONLY)


def _require_project_manager(actor: User, timesheet: Timesheet) -> None:
    """Only the project's PM at decision time may decide (business rule 9)."""
    if not (actor.is_active and timesheet.project.manager_id == actor.pk):
        raise NotAllowed(MESSAGE_MANAGER_ONLY)


def _require_transition(
    timesheet: Timesheet, target: TimesheetStatus, action: str
) -> None:
    if target not in ALLOWED_TRANSITIONS[TimesheetStatus(timesheet.status)]:
        raise InvalidTransition(
            MESSAGE_TRANSITION.format(
                status=timesheet.get_status_display().lower(), action=action
            ),
            details={"status": timesheet.status},
        )


def _validate_week(week_start: datetime.date) -> None:
    if not is_week_start(week_start):
        raise RuleViolation(MESSAGE_NOT_A_MONDAY, field=FIELD_WEEK_START)
    if week_start > get_current_week_start():
        raise RuleViolation(MESSAGE_FUTURE_WEEK, field=FIELD_WEEK_START)


def _validate_entries(
    *,
    consultant: User,
    project: Project,
    week_start: datetime.date,
    entries: Sequence[EntryInput],
    timesheet: Timesheet | None = None,
) -> None:
    """Apply business rules 1-3, 5, 6 and 7 to a set of entries.

    Errors about one day carry `details={"date": ...}`, so the UI can show
    them on that day's row and an API client can tell which day failed.

    `timesheet` is the one being edited, whose current entries are left out of
    the daily total because they are about to be replaced.
    """
    if not project.is_active:
        raise RuleViolation(MESSAGE_PROJECT_INACTIVE)

    repeated_dates = [
        day for day, count in Counter(e.date for e in entries).items() if count > 1
    ]
    if repeated_dates:
        raise RuleViolation(
            MESSAGE_DUPLICATE_DATE.format(date=repeated_dates[0]),
            field=FIELD_ENTRIES,
            details={"date": repeated_dates[0].isoformat()},
        )

    week_days = set(list_week_days(week_start))
    assignment = ProjectAssignment.objects.filter(
        project=project, consultant=consultant
    ).first()
    for entry in entries:
        validate_entry_minutes(entry.minutes)
        if entry.date not in week_days:
            raise RuleViolation(
                MESSAGE_DATE_OUTSIDE_WEEK.format(
                    date=entry.date, week_start=week_start
                ),
                field=FIELD_ENTRIES,
                details={"date": entry.date.isoformat()},
            )
        if entry.date < project.start_date or (
            project.end_date and entry.date > project.end_date
        ):
            raise RuleViolation(
                MESSAGE_DATE_OUTSIDE_PROJECT.format(date=entry.date),
                field=FIELD_ENTRIES,
                details={"date": entry.date.isoformat()},
            )
        if not _assignment_covers(assignment, entry.date):
            raise RuleViolation(
                MESSAGE_NOT_ASSIGNED.format(date=entry.date),
                field=FIELD_ENTRIES,
                details={"date": entry.date.isoformat()},
            )

    _validate_daily_totals(consultant=consultant, entries=entries, timesheet=timesheet)


def _assignment_covers(
    assignment: ProjectAssignment | None, day: datetime.date
) -> bool:
    if assignment is None or day < assignment.start_date:
        return False
    return assignment.end_date is None or day <= assignment.end_date


def _validate_daily_totals(
    *,
    consultant: User,
    entries: Sequence[EntryInput],
    timesheet: Timesheet | None,
) -> None:
    """Business rule 6: one consultant's total for a date is at most 24 hours."""
    other_entries = TimesheetEntry.objects.filter(
        timesheet__consultant=consultant, date__in=[e.date for e in entries]
    )
    if timesheet is not None:
        other_entries = other_entries.exclude(timesheet=timesheet)
    minutes_elsewhere = dict(
        other_entries.values_list("date").annotate(total=Sum("duration_minutes"))
    )
    for entry in entries:
        total = entry.minutes + minutes_elsewhere.get(entry.date, 0)
        if total > MAX_MINUTES_PER_DAY:
            raise RuleViolation(
                MESSAGE_DAILY_CAP.format(date=entry.date, total=format_duration(total)),
                field=FIELD_ENTRIES,
                details={"date": entry.date.isoformat()},
            )


# Helpers


def _lock_consultant(consultant: User) -> None:
    """Serialise one consultant's timesheet writes (see module docstring)."""
    User.objects.select_for_update().filter(pk=consultant.pk).first()


def _lock_timesheet(timesheet: Timesheet) -> Timesheet:
    return (
        Timesheet.objects.select_for_update(of=("self",))
        .select_related("project", "consultant")
        .get(pk=timesheet.pk)
    )


def _replace_entries(timesheet: Timesheet, entries: Sequence[EntryInput]) -> None:
    timesheet.entries.all().delete()
    TimesheetEntry.objects.bulk_create(
        TimesheetEntry(
            timesheet=timesheet,
            date=entry.date,
            duration_minutes=entry.minutes,
            note=entry.note.strip(),
        )
        for entry in entries
    )


def _summarise_entries(entries: Sequence[EntryInput]) -> dict[str, int]:
    """Audit data for entries: counts only, never note text."""
    return {
        "entry_count": len(entries),
        "total_minutes": sum(entry.minutes for entry in entries),
    }


def _list_current_entries(timesheet: Timesheet) -> list[EntryInput]:
    return [
        EntryInput(date=entry.date, minutes=entry.duration_minutes, note=entry.note)
        for entry in timesheet.entries.all()
    ]


def _submit_locked(
    *, actor: User, timesheet: Timesheet, channel: AuditChannel
) -> Timesheet:
    """Submit a timesheet whose row and consultant are already locked.

    Rules are checked again here, because an assignment may have ended or the
    project may have been deactivated since the draft was saved.
    """
    _require_transition(timesheet, TimesheetStatus.SUBMITTED, ACTION_SUBMITTED)
    entries = _list_current_entries(timesheet)
    if not entries:
        raise RuleViolation(MESSAGE_NO_ENTRIES, field=FIELD_ENTRIES)
    _validate_entries(
        consultant=timesheet.consultant,
        project=timesheet.project,
        week_start=timesheet.week_start,
        entries=entries,
        timesheet=timesheet,
    )

    timesheet.status = TimesheetStatus.SUBMITTED
    timesheet.submitted_at = timezone.now()
    timesheet.decided_by = None
    timesheet.decided_at = None
    timesheet.rejection_reason = ""
    timesheet.save()
    record_event(
        actor=actor,
        event_type=AuditEventType.TIMESHEET_SUBMITTED,
        entity_type=AuditEntityType.TIMESHEET,
        entity_id=timesheet.pk,
        channel=channel,
        data=_summarise_entries(entries),
    )
    return timesheet


# Services


@transaction.atomic
def create_timesheet(
    *,
    actor: User,
    project: Project,
    week_start: datetime.date,
    entries: Sequence[EntryInput],
    submit: bool = False,
    channel: AuditChannel,
) -> Timesheet:
    """Create the actor's timesheet for one project and week.

    With `submit=True` it is submitted in the same transaction. A timesheet
    that already exists for that project and week raises Conflict with its ID
    and status, so an API client can switch to updating it.
    """
    _require_consultant(actor)
    _lock_consultant(actor)
    _validate_week(week_start)
    _validate_entries(
        consultant=actor, project=project, week_start=week_start, entries=entries
    )

    existing = Timesheet.objects.filter(
        consultant=actor, project=project, week_start=week_start
    ).first()
    if existing:
        raise Conflict(
            MESSAGE_DUPLICATE_TIMESHEET,
            code=ErrorCode.DUPLICATE_TIMESHEET,
            details={"existing_id": existing.pk, "status": existing.status},
        )
    try:
        with transaction.atomic():
            timesheet = Timesheet.objects.create(
                consultant=actor, project=project, week_start=week_start
            )
    except IntegrityError as error:
        raise Conflict(
            MESSAGE_DUPLICATE_TIMESHEET, code=ErrorCode.DUPLICATE_TIMESHEET
        ) from error

    _replace_entries(timesheet, entries)
    record_event(
        actor=actor,
        event_type=AuditEventType.TIMESHEET_CREATED,
        entity_type=AuditEntityType.TIMESHEET,
        entity_id=timesheet.pk,
        channel=channel,
        data={
            "project": project.pk,
            "week_start": week_start,
            **_summarise_entries(entries),
        },
    )
    if submit:
        _submit_locked(actor=actor, timesheet=timesheet, channel=channel)
    return timesheet


@transaction.atomic
def update_timesheet(
    *,
    actor: User,
    timesheet: Timesheet,
    entries: Sequence[EntryInput],
    submit: bool = False,
    channel: AuditChannel,
) -> Timesheet:
    """Replace the entries of the actor's DRAFT or REJECTED timesheet (rule 8)."""
    _require_owner(actor, timesheet)
    _lock_consultant(actor)
    timesheet = _lock_timesheet(timesheet)
    if timesheet.status not in EDITABLE_STATUSES:
        raise InvalidTransition(
            MESSAGE_NOT_EDITABLE.format(status=timesheet.get_status_display().lower()),
            details={"status": timesheet.status},
        )
    _validate_entries(
        consultant=actor,
        project=timesheet.project,
        week_start=timesheet.week_start,
        entries=entries,
        timesheet=timesheet,
    )

    _replace_entries(timesheet, entries)
    timesheet.save()
    record_event(
        actor=actor,
        event_type=AuditEventType.TIMESHEET_UPDATED,
        entity_type=AuditEntityType.TIMESHEET,
        entity_id=timesheet.pk,
        channel=channel,
        data=_summarise_entries(entries),
    )
    if submit:
        _submit_locked(actor=actor, timesheet=timesheet, channel=channel)
    return timesheet


@transaction.atomic
def submit_timesheet(
    *, actor: User, timesheet: Timesheet, channel: AuditChannel
) -> Timesheet:
    """Hand a DRAFT or REJECTED timesheet to the project's PM."""
    _require_owner(actor, timesheet)
    _lock_consultant(actor)
    timesheet = _lock_timesheet(timesheet)
    return _submit_locked(actor=actor, timesheet=timesheet, channel=channel)


@transaction.atomic
def approve_timesheet(
    *, actor: User, timesheet: Timesheet, channel: AuditChannel
) -> Timesheet:
    timesheet = _lock_timesheet(timesheet)
    _require_project_manager(actor, timesheet)
    _require_transition(timesheet, TimesheetStatus.APPROVED, ACTION_APPROVED)

    timesheet.status = TimesheetStatus.APPROVED
    timesheet.decided_by = actor
    timesheet.decided_at = timezone.now()
    timesheet.save()
    record_event(
        actor=actor,
        event_type=AuditEventType.TIMESHEET_APPROVED,
        entity_type=AuditEntityType.TIMESHEET,
        entity_id=timesheet.pk,
        channel=channel,
    )
    return timesheet


@transaction.atomic
def reject_timesheet(
    *, actor: User, timesheet: Timesheet, reason: str, channel: AuditChannel
) -> Timesheet:
    """Reject the whole timesheet with a reason (business rule 10)."""
    reason = reason.strip()
    if not reason:
        raise RuleViolation(MESSAGE_REASON_REQUIRED, field=FIELD_REASON)
    timesheet = _lock_timesheet(timesheet)
    _require_project_manager(actor, timesheet)
    _require_transition(timesheet, TimesheetStatus.REJECTED, ACTION_REJECTED)

    timesheet.status = TimesheetStatus.REJECTED
    timesheet.decided_by = actor
    timesheet.decided_at = timezone.now()
    timesheet.rejection_reason = reason
    timesheet.save()
    record_event(
        actor=actor,
        event_type=AuditEventType.TIMESHEET_REJECTED,
        entity_type=AuditEntityType.TIMESHEET,
        entity_id=timesheet.pk,
        channel=channel,
        data={"reason": reason},
    )
    return timesheet


@transaction.atomic
def delete_timesheet(
    *, actor: User, timesheet: Timesheet, channel: AuditChannel
) -> None:
    """Delete the actor's DRAFT timesheet and its entries (A16).

    The audit event keeps the timesheet's ID, project and week after the row
    is gone.
    """
    _require_owner(actor, timesheet)
    timesheet = _lock_timesheet(timesheet)
    if timesheet.status != TimesheetStatus.DRAFT:
        raise InvalidTransition(
            MESSAGE_TRANSITION.format(
                status=timesheet.get_status_display().lower(), action=ACTION_DELETED
            ),
            details={"status": timesheet.status},
        )

    record_event(
        actor=actor,
        event_type=AuditEventType.TIMESHEET_DELETED,
        entity_type=AuditEntityType.TIMESHEET,
        entity_id=timesheet.pk,
        channel=channel,
        data={
            "project": timesheet.project_id,
            "week_start": timesheet.week_start,
            **_summarise_entries(_list_current_entries(timesheet)),
        },
    )
    timesheet.delete()
