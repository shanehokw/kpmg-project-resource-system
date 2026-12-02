"""Writes and rules for users (ADR 0001).

Administrators create, edit, deactivate and reactivate users and set their
passwords. Every user regenerates their own API token (ADR 0003). Like every
service, each function checks the actor's rights, runs
in one transaction and records an audit event (ADR 0005). Audit data never
holds a password.
"""

from typing import Any

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from rest_framework.authtoken.models import Token

from accounts.models import User, UserRole
from audit.models import AuditChannel, AuditEntityType, AuditEventType
from audit.services import record_event
from core.exceptions import (
    Conflict,
    ErrorCode,
    InvalidTransition,
    NotAllowed,
    RuleViolation,
)

FIELD_USERNAME = "username"
FIELD_PASSWORD = "password"
FIELD_ROLE = "role"

USER_EDITABLE_FIELDS = frozenset({"first_name", "last_name", "email", "role"})

MESSAGE_ADMIN_ONLY = "Only an Administrator can manage users."
MESSAGE_REQUIRED = "This field is required."
MESSAGE_DUPLICATE_USERNAME = "A user with this username already exists."
MESSAGE_SUPERUSER_NOT_ADMIN = "A superuser must hold the Administrator role."
MESSAGE_UNKNOWN_FIELDS = "These fields cannot be changed: {fields}."
MESSAGE_OWN_ROLE = "You cannot change your own role."
MESSAGE_ROLE_IN_USE = (
    "The role can only change while the user has no managed projects, "
    "assignments or timesheets."
)
MESSAGE_DEACTIVATE_SELF = "You cannot deactivate your own account."
MESSAGE_MANAGES_ACTIVE_PROJECTS = (
    "This Project Manager still manages active projects: {codes}. "
    "Give them a new Project Manager first."
)
MESSAGE_ALREADY_INACTIVE = "This user is already inactive."
MESSAGE_ALREADY_ACTIVE = "This user is already active."
MESSAGE_INACTIVE_TOKEN = "An inactive user cannot have an API token."


def _require_creator(actor: User | None, channel: AuditChannel) -> None:
    """An active Administrator creates users.

    With no actor, only the command line may create one: that is how the
    first Administrator is made, before anyone can sign in.
    """
    if actor is None:
        if channel != AuditChannel.CLI:
            raise NotAllowed(MESSAGE_ADMIN_ONLY)
        return
    if not (actor.is_active and actor.is_administrator):
        raise NotAllowed(MESSAGE_ADMIN_ONLY)


def _require_administrator(actor: User) -> None:
    if not (actor.is_active and actor.is_administrator):
        raise NotAllowed(MESSAGE_ADMIN_ONLY)


def _validate_password(password: str, user: User) -> None:
    """Django's password validators, reported on the password field."""
    try:
        validate_password(password, user=user)
    except ValidationError as error:
        raise RuleViolation(" ".join(error.messages), field=FIELD_PASSWORD) from error


def _lock_user(user: User) -> User:
    return User.objects.select_for_update().get(pk=user.pk)


def has_role_dependencies(user: User) -> bool:
    """Whether the user manages projects, or has assignments or timesheets.

    Business rule 11: the role can only change while all three are empty.
    """
    return (
        user.managed_projects.exists()
        or user.assignments.exists()
        or user.timesheets.exists()
    )


@transaction.atomic
def create_user(
    *,
    actor: User | None,
    username: str,
    password: str,
    role: UserRole,
    first_name: str = "",
    last_name: str = "",
    email: str = "",
    is_superuser: bool = False,
    channel: AuditChannel,
) -> User:
    """Create a user with one role and a password that passes the validators.

    A superuser is also staff, so they can open the read-only Django admin,
    and always holds the Administrator role (A19). The audit event never
    holds the password.
    """
    _require_creator(actor, channel)
    username = username.strip()
    if not username:
        raise RuleViolation(MESSAGE_REQUIRED, field=FIELD_USERNAME)
    if is_superuser and role != UserRole.ADMIN:
        raise RuleViolation(MESSAGE_SUPERUSER_NOT_ADMIN, field=FIELD_ROLE)
    if User.objects.filter(username=username).exists():
        raise Conflict(
            MESSAGE_DUPLICATE_USERNAME,
            code=ErrorCode.DUPLICATE_USERNAME,
            field=FIELD_USERNAME,
        )

    user = User(
        username=username,
        role=role,
        first_name=first_name.strip(),
        last_name=last_name.strip(),
        email=email.strip(),
        is_staff=is_superuser,
        is_superuser=is_superuser,
    )
    _validate_password(password, user)
    user.set_password(password)

    try:
        with transaction.atomic():
            user.save()
    except IntegrityError as error:
        raise Conflict(
            MESSAGE_DUPLICATE_USERNAME,
            code=ErrorCode.DUPLICATE_USERNAME,
            field=FIELD_USERNAME,
        ) from error

    record_event(
        actor=actor,
        event_type=AuditEventType.USER_CREATED,
        entity_type=AuditEntityType.USER,
        entity_id=user.pk,
        channel=channel,
        data={"username": username, "role": role, "is_superuser": is_superuser},
    )
    return user


@transaction.atomic
def update_user(
    *, actor: User, user: User, changes: dict[str, Any], channel: AuditChannel
) -> User:
    """Change a user's name, email or role. The username cannot change.

    The role changes only while the user has nothing that depends on it
    (business rule 11), never for yourself, and a superuser stays an
    Administrator.
    """
    _require_administrator(actor)
    unknown_fields = set(changes) - USER_EDITABLE_FIELDS
    if unknown_fields:
        raise RuleViolation(
            MESSAGE_UNKNOWN_FIELDS.format(fields=", ".join(sorted(unknown_fields)))
        )
    user = _lock_user(user)

    new_role = changes.get("role", user.role)
    if new_role != user.role:
        if user.pk == actor.pk:
            raise RuleViolation(MESSAGE_OWN_ROLE, field=FIELD_ROLE)
        if user.is_superuser:
            raise RuleViolation(MESSAGE_SUPERUSER_NOT_ADMIN, field=FIELD_ROLE)
        if has_role_dependencies(user):
            raise RuleViolation(MESSAGE_ROLE_IN_USE, field=FIELD_ROLE)

    changed_values = {}
    for field_name, new_value in changes.items():
        if isinstance(new_value, str):
            new_value = new_value.strip()
        old_value = getattr(user, field_name)
        if old_value != new_value:
            changed_values[field_name] = [old_value, new_value]
            setattr(user, field_name, new_value)
    if not changed_values:
        return user

    user.save()
    record_event(
        actor=actor,
        event_type=AuditEventType.USER_UPDATED,
        entity_type=AuditEntityType.USER,
        entity_id=user.pk,
        channel=channel,
        data=changed_values,
    )
    return user


@transaction.atomic
def set_user_password(
    *, actor: User, user: User, password: str, channel: AuditChannel
) -> User:
    """Set a new password for a user (A24: there is no reset by email)."""
    _require_administrator(actor)
    user = _lock_user(user)
    _validate_password(password, user)
    user.set_password(password)
    user.save(update_fields=["password"])
    record_event(
        actor=actor,
        event_type=AuditEventType.USER_UPDATED,
        entity_type=AuditEntityType.USER,
        entity_id=user.pk,
        channel=channel,
        data={"password_changed": True},
    )
    return user


@transaction.atomic
def deactivate_user(*, actor: User, user: User, channel: AuditChannel) -> User:
    """Stop a user signing in or calling the API. Their records stay (A16).

    Their API token is deleted (ADR 0003). A Project Manager must first hand
    over their active projects, so no submitted timesheet is left without
    anyone able to decide it.
    """
    _require_administrator(actor)
    user = _lock_user(user)
    if user.pk == actor.pk:
        raise NotAllowed(MESSAGE_DEACTIVATE_SELF)
    if not user.is_active:
        raise InvalidTransition(MESSAGE_ALREADY_INACTIVE)
    active_codes = list(
        user.managed_projects.filter(is_active=True).values_list("code", flat=True)
    )
    if active_codes:
        raise RuleViolation(
            MESSAGE_MANAGES_ACTIVE_PROJECTS.format(codes=", ".join(active_codes)),
            details={"project_codes": active_codes},
        )

    user.is_active = False
    user.save(update_fields=["is_active"])
    tokens_deleted, _ = Token.objects.filter(user=user).delete()
    record_event(
        actor=actor,
        event_type=AuditEventType.USER_DEACTIVATED,
        entity_type=AuditEntityType.USER,
        entity_id=user.pk,
        channel=channel,
        data={"api_token_deleted": bool(tokens_deleted)},
    )
    return user


@transaction.atomic
def reactivate_user(*, actor: User, user: User, channel: AuditChannel) -> User:
    """Let a deactivated user sign in again. They need a new API token."""
    _require_administrator(actor)
    user = _lock_user(user)
    if user.is_active:
        raise InvalidTransition(MESSAGE_ALREADY_ACTIVE)

    user.is_active = True
    user.save(update_fields=["is_active"])
    record_event(
        actor=actor,
        event_type=AuditEventType.USER_UPDATED,
        entity_type=AuditEntityType.USER,
        entity_id=user.pk,
        channel=channel,
        data={"is_active": [False, True]},
    )
    return user


@transaction.atomic
def regenerate_api_token(*, actor: User, channel: AuditChannel) -> str:
    """Replace the actor's API token with a new one and return its key.

    Each user has at most one token (ADR 0003), so the old key stops working
    at once. The audit event records whether a token was replaced, never a key.
    """
    user = _lock_user(actor)
    if not user.is_active:
        raise NotAllowed(MESSAGE_INACTIVE_TOKEN)
    tokens_deleted, _ = Token.objects.filter(user=user).delete()
    token = Token.objects.create(user=user)
    record_event(
        actor=user,
        event_type=AuditEventType.API_TOKEN_REGENERATED,
        entity_type=AuditEntityType.USER,
        entity_id=user.pk,
        channel=channel,
        data={"replaced_existing": bool(tokens_deleted)},
    )
    return token.key
