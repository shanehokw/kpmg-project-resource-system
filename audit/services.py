import logging
from typing import Any

from django.db import transaction

from accounts.models import User
from audit.models import AuditChannel, AuditEntityType, AuditEvent, AuditEventType
from core.logs import log_fields

logger = logging.getLogger(__name__)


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

    A log line follows once the transaction commits. It leaves `data` out,
    because data can hold note text (docs/PLAN.md section 5, Logging).
    """
    if not transaction.get_connection().in_atomic_block:
        raise AuditOutsideTransactionError(
            "record_event() must run inside transaction.atomic()."
        )
    event = AuditEvent.objects.create(
        actor=actor,
        event_type=event_type,
        entity_type=entity_type,
        entity_id=str(entity_id),
        channel=channel,
        data=data or {},
    )
    transaction.on_commit(
        lambda: log_fields(
            logger,
            event.event_type,
            entity_type=event.entity_type,
            entity_id=event.entity_id,
            actor_id=event.actor_id,
            channel=event.channel,
        )
    )
    return event
