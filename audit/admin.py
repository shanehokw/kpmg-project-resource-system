from django.contrib import admin

from audit.models import AuditEvent
from core.admin import ReadOnlyModelAdmin


@admin.register(AuditEvent)
class AuditEventAdmin(ReadOnlyModelAdmin):
    """Audit log browser for operations staff (ADR 0008)."""

    list_display = (
        "created_at",
        "event_type",
        "entity_type",
        "entity_id",
        "actor",
        "channel",
    )
    list_filter = ("event_type", "entity_type", "channel")
    search_fields = ("entity_id", "actor__username")
    date_hierarchy = "created_at"
