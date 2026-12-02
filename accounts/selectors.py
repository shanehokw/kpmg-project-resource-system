"""Reads of users shared by the template UI and the API."""

import datetime

from django.db.models import QuerySet
from rest_framework.authtoken.models import Token

from accounts.models import User, UserRole
from core.exceptions import NotFound

MESSAGE_USER_NOT_FOUND = "User not found."


def list_active_users_with_role(*, role: UserRole) -> QuerySet[User]:
    """Active users holding `role`, for pickers such as a project's manager."""
    return User.objects.filter(is_active=True, role=role).order_by(
        "first_name", "last_name", "username"
    )


def list_users() -> QuerySet[User]:
    """Every user for the Administrator's list: active first, then by role and name."""
    return User.objects.order_by(
        "-is_active", "role", "first_name", "last_name", "username"
    )


def get_user(*, user_id: int) -> User:
    """Return the user; raise NotFound if there is none.

    Only Administrators manage users, so there is no narrower scope.
    """
    try:
        return User.objects.get(pk=user_id)
    except User.DoesNotExist as error:
        raise NotFound(MESSAGE_USER_NOT_FOUND) from error


def get_api_token_created_at(*, user: User) -> datetime.datetime | None:
    """When the user's API token was made, or None if they have none.

    The key itself is shown only once, when it is generated.
    """
    return Token.objects.filter(user=user).values_list("created", flat=True).first()
