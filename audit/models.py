from django.conf import settings
from django.core.serializers.json import DjangoJSONEncoder
from django.db import models

EVENT_TYPE_MAX_LENGTH = 64
ENTITY_TYPE_MAX_LENGTH = 32
ENTITY_ID_MAX_LENGTH = 64
CHANNEL_MAX_LENGTH = 8


class AuditEventType(models.TextChoices):
    """Every business event the system records (ADR 0005).

    Values are dotted `entity.past_tense_verb` so they group by entity
    (README, Database columns).
    """

    USER_CREATED = "user.created", "User created"
    USER_UPDATED = "user.updated", "User updated"
    USER_DEACTIVATED = "user.deactivated", "User deactivated"
    PROJECT_CREATED = "project.created", "Project created"
    PROJECT_UPDATED = "project.updated", "Project updated"
    ASSIGNMENT_ADDED = "assignment.added", "Assignment added"
    ASSIGNMENT_ENDED = "assignment.ended", "Assignment ended"
    TIMESHEET_CREATED = "timesheet.created", "Timesheet created"
    TIMESHEET_UPDATED = "timesheet.updated", "Timesheet updated"
    TIMESHEET_DELETED = "timesheet.deleted", "Timesheet deleted"
    TIMESHEET_SUBMITTED = "timesheet.submitted", "Timesheet submitted"
    TIMESHEET_APPROVED = "timesheet.approved", "Timesheet approved"
    TIMESHEET_REJECTED = "timesheet.rejected", "Timesheet rejected"
    API_TOKEN_REGENERATED = "api_token.regenerated", "API token regenerated"


class AuditEntityType(models.TextChoices):
    USER = "USER", "User"
    PROJECT = "PROJECT", "Project"
    ASSIGNMENT = "ASSIGNMENT", "Assignment"
    TIMESHEET = "TIMESHEET", "Timesheet"


class AuditChannel(models.TextChoices):
    """Where an action came from (CONTEXT.md, Channel)."""

    UI = "UI", "Web UI"
    API = "API", "Integration API"
    CLI = "CLI", "Command line"


class AuditEventImmutableError(Exception):
    """Raised when code tries to change or delete a recorded audit event."""


class AuditEvent(models.Model):
    """A permanent record of who did what to which record (CONTEXT.md, Audit event).

    Rows are only ever inserted, by `record_event()` inside the same transaction
    as the change. `entity_type` plus `entity_id` stay readable after the target
    is deactivated (ADR 0005). `data` holds changed values only, never
    passwords or tokens.
    """

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        # Null only for system tasks that act without a signed-in person.
        null=True,
        blank=True,
        related_name="audit_events",
    )
    event_type = models.CharField(
        max_length=EVENT_TYPE_MAX_LENGTH, choices=AuditEventType.choices
    )
    entity_type = models.CharField(
        max_length=ENTITY_TYPE_MAX_LENGTH, choices=AuditEntityType.choices
    )
    entity_id = models.CharField(max_length=ENTITY_ID_MAX_LENGTH)
    data = models.JSONField(default=dict, blank=True, encoder=DjangoJSONEncoder)
    channel = models.CharField(
        max_length=CHANNEL_MAX_LENGTH, choices=AuditChannel.choices
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["entity_type", "entity_id"], name="audit_entity_idx"),
            models.Index(fields=["created_at"], name="audit_created_at_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.event_type} {self.entity_type}:{self.entity_id}"

    def save(self, *args, **kwargs) -> None:
        if not self._state.adding:
            raise AuditEventImmutableError("Audit events cannot be changed.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise AuditEventImmutableError("Audit events cannot be deleted.")
