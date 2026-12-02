"""Django admin as a read-only operations tool (ADR 0008).

All writes go through the application's services so that business rules and
the audit trail cannot be bypassed. Django admin is therefore limited to
superusers and every model is registered read-only.
"""

from django.contrib import admin
from django.contrib.admin import AdminSite
from django.http import HttpRequest


class SuperuserAdminSite(AdminSite):
    site_header = "Timesheets operations (read-only)"
    site_title = "Timesheets operations"

    def has_permission(self, request: HttpRequest) -> bool:
        return request.user.is_active and request.user.is_superuser


class ReadOnlyModelAdmin(admin.ModelAdmin):
    """Base class for every model registered in Django admin."""

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj=None) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj=None) -> bool:
        return False
