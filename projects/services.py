"""Writes and business rules for projects and assignments (ADR 0001).

Every function takes the acting user first, checks their rights itself, runs in
one transaction and records an audit event (ADR 0005).
"""

import datetime
from typing import Any

from django.db import IntegrityError, transaction

from accounts.models import User
from audit.models import AuditChannel, AuditEntityType, AuditEventType
from audit.services import record_event
from core.exceptions import Conflict, ErrorCode, NotAllowed, RuleViolation
from projects.models import Project, ProjectAssignment

PROJECT_EDITABLE_FIELDS = frozenset(
    {"name", "client", "manager", "start_date", "end_date", "is_active"}
)

MESSAGE_ADMIN_ONLY = "Only an Administrator can do this."
MESSAGE_ADMIN_OR_MANAGER_ONLY = (
    "Only an Administrator or this project's Project Manager can do this."
)
MESSAGE_MANAGER_NOT_PM = "The project manager must be an active Project Manager."
MESSAGE_END_BEFORE_START = "The end date cannot be before the start date."
MESSAGE_REQUIRED = "This field is required."
MESSAGE_DUPLICATE_CODE = "A project with this code already exists."
MESSAGE_UNKNOWN_FIELDS = "These fields cannot be changed: {fields}."
MESSAGE_PROJECT_INACTIVE = "This project is inactive."
MESSAGE_ASSIGNEE_NOT_CONSULTANT = "Only an active Consultant can be assigned."
MESSAGE_DUPLICATE_ASSIGNMENT = (
    "This consultant already has an assignment on this project."
)
MESSAGE_ASSIGNMENT_BEFORE_PROJECT = (
    "The assignment cannot start before the project starts."
)
MESSAGE_ASSIGNMENT_AFTER_PROJECT = "The assignment cannot end after the project ends."


def can_manage_project(user: User, project: Project) -> bool:
    """Administrators manage every project; a PM manages their own."""
    return user.is_active and (user.is_administrator or project.manager_id == user.pk)


def _require_administrator(actor: User) -> None:
    if not (actor.is_active and actor.is_administrator):
        raise NotAllowed(MESSAGE_ADMIN_ONLY)


def _require_project_manager_or_administrator(actor: User, project: Project) -> None:
    if not can_manage_project(actor, project):
        raise NotAllowed(MESSAGE_ADMIN_OR_MANAGER_ONLY)


def _validate_date_range(
    start_date: datetime.date, end_date: datetime.date | None
) -> None:
    if end_date is not None and end_date < start_date:
        raise RuleViolation(MESSAGE_END_BEFORE_START, field="end_date")


def _validate_manager(manager: User) -> None:
    if not (manager.is_active and manager.is_project_manager):
        raise RuleViolation(MESSAGE_MANAGER_NOT_PM, field="manager")


def _describe_value(value: Any) -> Any:
    """Make a field value safe for the audit log: users become their ID."""
    return value.pk if isinstance(value, User) else value


@transaction.atomic
def create_project(
    *,
    actor: User,
    code: str,
    name: str,
    client: str,
    manager: User,
    start_date: datetime.date,
    end_date: datetime.date | None = None,
    channel: AuditChannel,
) -> Project:
    _require_administrator(actor)
    code = code.strip()
    if not code:
        raise RuleViolation(MESSAGE_REQUIRED, field="code")
    _validate_manager(manager)
    _validate_date_range(start_date, end_date)
    if Project.objects.filter(code=code).exists():
        raise Conflict(
            MESSAGE_DUPLICATE_CODE, code=ErrorCode.DUPLICATE_PROJECT_CODE, field="code"
        )

    try:
        with transaction.atomic():
            project = Project.objects.create(
                code=code,
                name=name.strip(),
                client=client.strip(),
                manager=manager,
                start_date=start_date,
                end_date=end_date,
            )
    except IntegrityError as error:
        # Another request created the same code between the check and the insert.
        raise Conflict(
            MESSAGE_DUPLICATE_CODE, code=ErrorCode.DUPLICATE_PROJECT_CODE, field="code"
        ) from error

    record_event(
        actor=actor,
        event_type=AuditEventType.PROJECT_CREATED,
        entity_type=AuditEntityType.PROJECT,
        entity_id=project.pk,
        channel=channel,
        data={
            "code": project.code,
            "manager": manager.pk,
            "start_date": start_date,
            "end_date": end_date,
        },
    )
    return project


@transaction.atomic
def update_project(
    *,
    actor: User,
    project: Project,
    changes: dict[str, Any],
    channel: AuditChannel,
) -> Project:
    """Change a project's editable fields. The code cannot change.

    Setting `is_active` to False deactivates the project: no new assignments
    or timesheets, but pending timesheets can still be decided.
    """
    _require_administrator(actor)
    unknown_fields = set(changes) - PROJECT_EDITABLE_FIELDS
    if unknown_fields:
        raise RuleViolation(
            MESSAGE_UNKNOWN_FIELDS.format(fields=", ".join(sorted(unknown_fields)))
        )

    project = Project.objects.select_for_update().get(pk=project.pk)
    if "manager" in changes:
        _validate_manager(changes["manager"])
    _validate_date_range(
        changes.get("start_date", project.start_date),
        changes.get("end_date", project.end_date),
    )

    changed_values = {}
    for field_name, new_value in changes.items():
        old_value = getattr(project, field_name)
        if old_value != new_value:
            changed_values[field_name] = [
                _describe_value(old_value),
                _describe_value(new_value),
            ]
            setattr(project, field_name, new_value)
    if not changed_values:
        return project

    project.save()
    record_event(
        actor=actor,
        event_type=AuditEventType.PROJECT_UPDATED,
        entity_type=AuditEntityType.PROJECT,
        entity_id=project.pk,
        channel=channel,
        data=changed_values,
    )
    return project


@transaction.atomic
def assign_consultant(
    *,
    actor: User,
    project: Project,
    consultant: User,
    start_date: datetime.date,
    end_date: datetime.date | None = None,
    channel: AuditChannel,
) -> ProjectAssignment:
    """Place a consultant on a project for a date range (business rule 7)."""
    _require_project_manager_or_administrator(actor, project)
    if not project.is_active:
        raise RuleViolation(MESSAGE_PROJECT_INACTIVE)
    if not (consultant.is_active and consultant.is_consultant):
        raise RuleViolation(MESSAGE_ASSIGNEE_NOT_CONSULTANT, field="consultant")
    _validate_date_range(start_date, end_date)
    if start_date < project.start_date:
        raise RuleViolation(MESSAGE_ASSIGNMENT_BEFORE_PROJECT, field="start_date")
    if project.end_date and (end_date is None or end_date > project.end_date):
        raise RuleViolation(MESSAGE_ASSIGNMENT_AFTER_PROJECT, field="end_date")

    existing = ProjectAssignment.objects.filter(
        project=project, consultant=consultant
    ).first()
    if existing:
        raise Conflict(
            MESSAGE_DUPLICATE_ASSIGNMENT,
            code=ErrorCode.DUPLICATE_ASSIGNMENT,
            details={"existing_id": existing.pk},
        )

    try:
        with transaction.atomic():
            assignment = ProjectAssignment.objects.create(
                project=project,
                consultant=consultant,
                start_date=start_date,
                end_date=end_date,
                assigned_by=actor,
            )
    except IntegrityError as error:
        raise Conflict(
            MESSAGE_DUPLICATE_ASSIGNMENT, code=ErrorCode.DUPLICATE_ASSIGNMENT
        ) from error

    record_event(
        actor=actor,
        event_type=AuditEventType.ASSIGNMENT_ADDED,
        entity_type=AuditEntityType.ASSIGNMENT,
        entity_id=assignment.pk,
        channel=channel,
        data={
            "project": project.pk,
            "consultant": consultant.pk,
            "start_date": start_date,
            "end_date": end_date,
        },
    )
    return assignment


@transaction.atomic
def end_assignment(
    *,
    actor: User,
    assignment: ProjectAssignment,
    end_date: datetime.date,
    channel: AuditChannel,
) -> ProjectAssignment:
    """End an assignment by setting its end date; the row stays (rule 13).

    Existing timesheets stay visible, and submitted ones can still be decided.
    """
    assignment = (
        ProjectAssignment.objects.select_for_update()
        .select_related("project")
        .get(pk=assignment.pk)
    )
    _require_project_manager_or_administrator(actor, assignment.project)
    _validate_date_range(assignment.start_date, end_date)

    previous_end_date = assignment.end_date
    assignment.end_date = end_date
    assignment.save(update_fields=["end_date"])
    record_event(
        actor=actor,
        event_type=AuditEventType.ASSIGNMENT_ENDED,
        entity_type=AuditEntityType.ASSIGNMENT,
        entity_id=assignment.pk,
        channel=channel,
        data={"end_date": [previous_end_date, end_date]},
    )
    return assignment
