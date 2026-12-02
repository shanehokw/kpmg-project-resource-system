"""Display helpers for timesheet templates."""

from django import template

from timesheets.durations import format_duration
from timesheets.models import TimesheetStatus

register = template.Library()

STATUS_BADGE_CLASSES = {
    TimesheetStatus.DRAFT: "text-bg-secondary",
    TimesheetStatus.SUBMITTED: "text-bg-primary",
    TimesheetStatus.APPROVED: "text-bg-success",
    TimesheetStatus.REJECTED: "text-bg-danger",
}


@register.filter
def format_minutes(minutes: int | None) -> str:
    """Show minutes as a Duration such as `4h 30m`; no minutes shows `0m`."""
    return format_duration(minutes or 0)


@register.filter
def get_status_badge_class(status: str) -> str:
    return STATUS_BADGE_CLASSES[TimesheetStatus(status)]
