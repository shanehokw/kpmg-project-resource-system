from django.contrib import admin

from core.admin import ReadOnlyModelAdmin
from timesheets.models import Timesheet, TimesheetEntry


class TimesheetEntryInline(admin.TabularInline):
    model = TimesheetEntry
    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False


@admin.register(Timesheet)
class TimesheetAdmin(ReadOnlyModelAdmin):
    list_display = ("consultant", "project", "week_start", "status", "decided_by")
    list_filter = ("status", "project")
    search_fields = ("consultant__username", "project__code")
    date_hierarchy = "week_start"
    inlines = [TimesheetEntryInline]
