import pytest

from accounts.models import UserRole
from accounts.services import create_user
from audit.models import AuditChannel, AuditEvent, AuditEventType
from core.exceptions import Conflict, ErrorCode, NotAllowed, RuleViolation

STRONG_PASSWORD = "correct-horse-battery-41"


@pytest.mark.django_db
def test_administrator_creates_user_with_audit_event_without_password(
    administrator,
):
    user = create_user(
        actor=administrator,
        username="consultant.new",
        password=STRONG_PASSWORD,
        role=UserRole.CONSULTANT,
        channel=AuditChannel.UI,
    )

    assert user.check_password(STRONG_PASSWORD)
    event = AuditEvent.objects.get(event_type=AuditEventType.USER_CREATED)
    assert event.actor == administrator
    assert STRONG_PASSWORD not in str(event.data)


@pytest.mark.django_db
def test_manager_cannot_create_user(manager):
    with pytest.raises(NotAllowed):
        create_user(
            actor=manager,
            username="consultant.new",
            password=STRONG_PASSWORD,
            role=UserRole.CONSULTANT,
            channel=AuditChannel.UI,
        )


@pytest.mark.django_db
def test_create_user_without_actor_outside_cli_raises():
    with pytest.raises(NotAllowed):
        create_user(
            actor=None,
            username="admin.new",
            password=STRONG_PASSWORD,
            role=UserRole.ADMIN,
            channel=AuditChannel.API,
        )


@pytest.mark.django_db
def test_weak_password_raises_on_password_field(administrator):
    with pytest.raises(RuleViolation) as error:
        create_user(
            actor=administrator,
            username="consultant.new",
            password="password",
            role=UserRole.CONSULTANT,
            channel=AuditChannel.UI,
        )

    assert error.value.field == "password"


@pytest.mark.django_db
def test_duplicate_username_raises_conflict(administrator, consultant):
    with pytest.raises(Conflict) as error:
        create_user(
            actor=administrator,
            username=consultant.username,
            password=STRONG_PASSWORD,
            role=UserRole.CONSULTANT,
            channel=AuditChannel.UI,
        )

    assert error.value.code == ErrorCode.DUPLICATE_USERNAME


@pytest.mark.django_db
def test_superuser_must_be_administrator(administrator):
    with pytest.raises(RuleViolation):
        create_user(
            actor=administrator,
            username="pm.super",
            password=STRONG_PASSWORD,
            role=UserRole.PM,
            is_superuser=True,
            channel=AuditChannel.UI,
        )
