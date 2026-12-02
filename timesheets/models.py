from django.conf import settings
from django.db import models

from projects.models import Project

STATUS_MAX_LENGTH = 20
ENTRY_NOTE_MAX_LENGTH = 500


class TimesheetStatus(models.TextChoices):
    """Where a Timesheet is in approval (CONTEXT.md, Status).

    Allowed moves between statuses live in the timesheet services.
    """

    DRAFT = "DRAFT", "Draft"
    SUBMITTED = "SUBMITTED", "Submitted"
    APPROVED = "APPROVED", "Approved"
    REJECTED = "REJECTED", "Rejected"


class TimesheetQuerySet(models.QuerySet):
    def visible_to(self, user) -> "TimesheetQuerySet":
        """Timesheets the user may see (ADR 0006).

        Administrators see all, a Project Manager sees timesheets on the
        projects they currently manage, and a Consultant sees their own.
        """
        if not user.is_active:
            return self.none()
        if user.is_administrator:
            return self.all()
        if user.is_project_manager:
            return self.filter(project__manager=user)
        return self.filter(consultant=user)


class Timesheet(models.Model):
    """One Consultant's hours on one Project for one Week (ADR 0002).

    `week_start` is the Monday of the week; that and every other value rule is
    enforced in the timesheet services.
    """

    consultant = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="timesheets",
    )
    project = models.ForeignKey(
        Project, on_delete=models.PROTECT, related_name="timesheets"
    )
    week_start = models.DateField()
    status = models.CharField(
        max_length=STATUS_MAX_LENGTH,
        choices=TimesheetStatus.choices,
        default=TimesheetStatus.DRAFT,
    )
    submitted_at = models.DateTimeField(null=True, blank=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = TimesheetQuerySet.as_manager()

    class Meta:
        ordering = ["-week_start", "project__code"]
        constraints = [
            models.UniqueConstraint(
                fields=["consultant", "project", "week_start"],
                name="unique_timesheet_per_consultant_project_week",
            ),
        ]
        indexes = [
            # The PM approvals queue filters by project and status.
            models.Index(
                fields=["project", "status"], name="timesheet_project_status_idx"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.consultant} {self.project.code} week of {self.week_start}"


class TimesheetEntry(models.Model):
    """The time recorded on a Timesheet for one day (CONTEXT.md, Entry).

    Durations are whole minutes (ADR 0007). A plain IntegerField is used rather
    than PositiveIntegerField, which would add a database check; the limits
    live in the services.
    """

    timesheet = models.ForeignKey(
        Timesheet,
        # Entries belong to their timesheet: deleting a DRAFT timesheet, the one
        # delete the system allows, removes its entries with it.
        on_delete=models.CASCADE,
        related_name="entries",
    )
    date = models.DateField()
    duration_minutes = models.IntegerField()
    note = models.CharField(max_length=ENTRY_NOTE_MAX_LENGTH, blank=True)

    class Meta:
        ordering = ["date"]
        constraints = [
            models.UniqueConstraint(
                fields=["timesheet", "date"],
                name="unique_entry_per_timesheet_date",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.date}: {self.duration_minutes} min"
