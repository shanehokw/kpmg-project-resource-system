import pytest

from audit.models import (
    AuditChannel,
    AuditEntityType,
    AuditEvent,
    AuditEventImmutableError,
    AuditEventType,
)


@pytest.fixture
def audit_event():
    return AuditEvent.objects.create(
        event_type=AuditEventType.PROJECT_CREATED,
        entity_type=AuditEntityType.PROJECT,
        entity_id="1",
        data={"code": "ALPHA"},
        channel=AuditChannel.CLI,
    )


@pytest.mark.django_db
def test_saving_existing_audit_event_raises(audit_event):
    audit_event.entity_id = "2"

    with pytest.raises(AuditEventImmutableError):
        audit_event.save()


@pytest.mark.django_db
def test_deleting_audit_event_raises(audit_event):
    with pytest.raises(AuditEventImmutableError):
        audit_event.delete()

    assert AuditEvent.objects.filter(pk=audit_event.pk).exists()
