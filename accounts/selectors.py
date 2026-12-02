"""Reads of users shared by the template UI and the API."""

from django.db.models import QuerySet

from accounts.models import User, UserRole


def list_active_users_with_role(*, role: UserRole) -> QuerySet[User]:
    """Active users holding `role`, for pickers such as a project's manager."""
    return User.objects.filter(is_active=True, role=role).order_by(
        "first_name", "last_name", "username"
    )
