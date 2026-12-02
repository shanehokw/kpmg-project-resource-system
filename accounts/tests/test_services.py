import pytest
from rest_framework.authtoken.models import Token

from accounts.models import UserRole
from accounts.services import (
    create_user,
    deactivate_user,
    reactivate_user,
    regenerate_api_token,
    set_user_password,
    update_user,
)
from audit.models import AuditChannel, AuditEvent, AuditEventType
from core.exceptions import (
    Conflict,
    ErrorCode,
    InvalidTransition,
    NotAllowed,
    RuleViolation,
)

CHANNEL = AuditChannel.UI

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


# update_user


@pytest.mark.django_db
def test_role_change_without_dependencies_is_audited(administrator, consultant):
    update_user(
        actor=administrator,
        user=consultant,
        changes={"role": UserRole.PM},
        channel=CHANNEL,
    )

    consultant.refresh_from_db()
    assert consultant.role == UserRole.PM
    event = AuditEvent.objects.get(event_type=AuditEventType.USER_UPDATED)
    assert event.data == {"role": [UserRole.CONSULTANT, UserRole.PM]}


@pytest.mark.django_db
def test_role_change_with_assignment_raises(administrator, consultant, assignment):
    with pytest.raises(RuleViolation) as error:
        update_user(
            actor=administrator,
            user=consultant,
            changes={"role": UserRole.PM},
            channel=CHANNEL,
        )

    assert error.value.field == "role"


@pytest.mark.django_db
def test_administrator_cannot_change_own_role(administrator):
    with pytest.raises(RuleViolation):
        update_user(
            actor=administrator,
            user=administrator,
            changes={"role": UserRole.CONSULTANT},
            channel=CHANNEL,
        )


@pytest.mark.django_db
def test_username_cannot_be_changed(administrator, consultant):
    with pytest.raises(RuleViolation):
        update_user(
            actor=administrator,
            user=consultant,
            changes={"username": "renamed"},
            channel=CHANNEL,
        )


# set_user_password


@pytest.mark.django_db
def test_set_password_records_event_without_password(administrator, consultant):
    set_user_password(
        actor=administrator,
        user=consultant,
        password=STRONG_PASSWORD,
        channel=CHANNEL,
    )

    consultant.refresh_from_db()
    assert consultant.check_password(STRONG_PASSWORD)
    event = AuditEvent.objects.get(event_type=AuditEventType.USER_UPDATED)
    assert event.data == {"password_changed": True}


@pytest.mark.django_db
def test_set_weak_password_raises(administrator, consultant):
    with pytest.raises(RuleViolation) as error:
        set_user_password(
            actor=administrator, user=consultant, password="12345678", channel=CHANNEL
        )

    assert error.value.field == "password"


# deactivate_user and reactivate_user


@pytest.mark.django_db
def test_deactivate_consultant_deletes_api_token(administrator, consultant):
    Token.objects.create(user=consultant)

    deactivate_user(actor=administrator, user=consultant, channel=CHANNEL)

    consultant.refresh_from_db()
    assert not consultant.is_active
    assert not Token.objects.exists()
    event = AuditEvent.objects.get(event_type=AuditEventType.USER_DEACTIVATED)
    assert event.data == {"api_token_deleted": True}


@pytest.mark.django_db
def test_deactivate_manager_of_active_project_raises(administrator, manager, project):
    with pytest.raises(RuleViolation) as error:
        deactivate_user(actor=administrator, user=manager, channel=CHANNEL)

    assert error.value.details == {"project_codes": [project.code]}


@pytest.mark.django_db
def test_administrator_cannot_deactivate_self(administrator):
    with pytest.raises(NotAllowed):
        deactivate_user(actor=administrator, user=administrator, channel=CHANNEL)


@pytest.mark.django_db
def test_reactivate_then_reactivate_again_raises(administrator, consultant):
    deactivate_user(actor=administrator, user=consultant, channel=CHANNEL)
    reactivate_user(actor=administrator, user=consultant, channel=CHANNEL)

    with pytest.raises(InvalidTransition):
        reactivate_user(actor=administrator, user=consultant, channel=CHANNEL)


@pytest.mark.django_db
def test_regenerating_token_replaces_old_key_and_audits_without_key(consultant):
    old_key = Token.objects.create(user=consultant).key

    new_key = regenerate_api_token(actor=consultant, channel=CHANNEL)

    assert new_key != old_key
    assert Token.objects.get(user=consultant).key == new_key
    event = AuditEvent.objects.get(event_type=AuditEventType.API_TOKEN_REGENERATED)
    assert event.actor == consultant
    assert event.entity_id == str(consultant.pk)
    assert event.data == {"replaced_existing": True}
    assert new_key not in str(event.data)


@pytest.mark.django_db
def test_first_token_records_no_replacement(manager):
    regenerate_api_token(actor=manager, channel=CHANNEL)

    event = AuditEvent.objects.get(event_type=AuditEventType.API_TOKEN_REGENERATED)
    assert event.data == {"replaced_existing": False}


@pytest.mark.django_db
def test_inactive_user_cannot_get_token(consultant):
    consultant.is_active = False
    consultant.save()

    with pytest.raises(NotAllowed):
        regenerate_api_token(actor=consultant, channel=CHANNEL)

    assert not Token.objects.filter(user=consultant).exists()
