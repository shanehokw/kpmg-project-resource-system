from django.contrib.auth.models import AbstractUser
from django.contrib.auth.models import UserManager as DjangoUserManager
from django.db import models

ROLE_MAX_LENGTH = 20


class UserRole(models.TextChoices):
    """The one role each person has (CONTEXT.md, Role)."""

    ADMIN = "ADMIN", "Administrator"
    PM = "PM", "Project Manager"
    CONSULTANT = "CONSULTANT", "Consultant"


class UserManager(DjangoUserManager):
    def create_superuser(self, username, email=None, password=None, **extra_fields):
        """Superusers are operations staff and always hold the Administrator role."""
        extra_fields.setdefault("role", UserRole.ADMIN)
        return super().create_superuser(username, email, password, **extra_fields)


class User(AbstractUser):
    """A person who signs in.

    `role` drives every permission check in the UI and API. Django's own
    `is_staff` and `is_superuser` flags only control the read-only Django admin
    (ADR 0008).
    """

    role = models.CharField(
        max_length=ROLE_MAX_LENGTH,
        choices=UserRole.choices,
        default=UserRole.CONSULTANT,
    )

    objects = UserManager()

    @property
    def is_administrator(self) -> bool:
        return self.role == UserRole.ADMIN

    @property
    def is_project_manager(self) -> bool:
        return self.role == UserRole.PM

    @property
    def is_consultant(self) -> bool:
        return self.role == UserRole.CONSULTANT
