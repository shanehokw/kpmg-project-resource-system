"""Coarse role gates for API views (docs/PLAN.md section 1, Enforcement).

They give a clean early 403. Record scoping (404) comes from the selectors,
and the services check the actor's rights again on every write.
"""

from rest_framework.permissions import BasePermission

from accounts.models import UserRole


class HasRole(BasePermission):
    """Allow active users whose role is in `allowed_roles`."""

    allowed_roles: frozenset[UserRole] = frozenset()
    message = "Your role cannot use this endpoint."

    def has_permission(self, request, view) -> bool:
        user = request.user
        return bool(user and user.is_active and user.role in self.allowed_roles)


class IsConsultant(HasRole):
    allowed_roles = frozenset({UserRole.CONSULTANT})
    message = "Only Consultants can use this endpoint."


class IsProjectManager(HasRole):
    allowed_roles = frozenset({UserRole.PM})
    message = "Only Project Managers can use this endpoint."


class IsProjectManagerOrAdministrator(HasRole):
    allowed_roles = frozenset({UserRole.PM, UserRole.ADMIN})
    message = "Only Project Managers and Administrators can use this endpoint."
