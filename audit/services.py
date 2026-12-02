from typing import Any

from django.db import transaction

from accounts.models import User
from audit.models import AuditChannel, AuditEntityType, AuditEvent, AuditEventType


class AuditOutsideTransactionError(RuntimeError):
    """Raised when an audit event is recorded outside a database transaction."""


def record_event(
    *,
    actor: User | None,
    event_type: AuditEventType,
    entity_type: AuditEntityType,
    entity_id: int | str,
    channel: AuditChannel,
    data: dict[str, Any] | None = None,
) -> AuditEvent:
    """Record one business event (ADR 0005).

    Must run inside the same `transaction.atomic()` block as the change it
    describes, so the change and its audit event commit or roll back together.
    `data` holds changed values only, never passwords or tokens.
    """
    if not transaction.get_connection().in_atomic_block:
        raise AuditOutsideTransactionError(
            "record_event() must run inside transaction.atomic()."
        )
    return AuditEvent.objects.create(
        actor=actor,
        event_type=event_type,
        entity_type=entity_type,
        entity_id=str(entity_id),
        channel=channel,
        data=data or {},
    )
