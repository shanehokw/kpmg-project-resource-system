"""Reads of the audit log for the template UI."""

from audit.models import AuditEntityType, AuditEvent


def list_entity_events(
    *, entity_type: AuditEntityType, entity_id: int | str
) -> list[AuditEvent]:
    """Events for one record, oldest first.

    Callers must have already checked that the user may see the record.
    """
    return list(
        AuditEvent.objects.filter(entity_type=entity_type, entity_id=str(entity_id))
        .select_related("actor")
        .order_by("created_at", "pk")
    )
