"""Writes and rules for users (ADR 0001).

Only `create_user` exists so far; editing and deactivating users is Tier 2 in
docs/PLAN.md. Like every service it checks the actor's rights, runs in one
transaction and records an audit event (ADR 0005).
"""

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from accounts.models import User, UserRole
from audit.models import AuditChannel, AuditEntityType, AuditEventType
from audit.services import record_event
from core.exceptions import Conflict, ErrorCode, NotAllowed, RuleViolation

FIELD_USERNAME = "username"
FIELD_PASSWORD = "password"
FIELD_ROLE = "role"

MESSAGE_ADMIN_ONLY = "Only an Administrator can create users."
MESSAGE_REQUIRED = "This field is required."
MESSAGE_DUPLICATE_USERNAME = "A user with this username already exists."
MESSAGE_SUPERUSER_NOT_ADMIN = "A superuser must hold the Administrator role."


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
    try:
        validate_password(password, user=user)
    except ValidationError as error:
        raise RuleViolation(" ".join(error.messages), field=FIELD_PASSWORD) from error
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
