from django.contrib import admin

from core.admin import ReadOnlyModelAdmin
from projects.models import Project, ProjectAssignment


@admin.register(Project)
class ProjectAdmin(ReadOnlyModelAdmin):
    list_display = ("code", "name", "client", "manager", "is_active", "start_date")
    list_filter = ("is_active",)
    search_fields = ("code", "name", "client")


@admin.register(ProjectAssignment)
class ProjectAssignmentAdmin(ReadOnlyModelAdmin):
    list_display = ("project", "consultant", "start_date", "end_date")
    list_filter = ("project",)
    search_fields = ("project__code", "consultant__username")
