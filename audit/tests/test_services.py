import pytest

from audit.models import AuditChannel, AuditEntityType, AuditEventType
from audit.services import AuditOutsideTransactionError, record_event


@pytest.mark.django_db(transaction=True)
def test_record_event_outside_transaction_raises():
    with pytest.raises(AuditOutsideTransactionError):
        record_event(
            actor=None,
            event_type=AuditEventType.PROJECT_CREATED,
            entity_type=AuditEntityType.PROJECT,
            entity_id=1,
            channel=AuditChannel.CLI,
        )
