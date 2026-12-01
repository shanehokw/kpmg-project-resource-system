from django.conf import settings
from django.db import models

PROJECT_CODE_MAX_LENGTH = 20
PROJECT_NAME_MAX_LENGTH = 200
CLIENT_NAME_MAX_LENGTH = 200


class Project(models.Model):
    """A piece of client work with one Project Manager (CONTEXT.md, Project).

    The manager must hold the PM role; that rule lives in the project services,
    not in the database (README, Database columns).
    """

    code = models.CharField(max_length=PROJECT_CODE_MAX_LENGTH)
    name = models.CharField(max_length=PROJECT_NAME_MAX_LENGTH)
    client = models.CharField(max_length=CLIENT_NAME_MAX_LENGTH)
    manager = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="managed_projects",
    )
    start_date = models.DateField()
    end_date = models.DateField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["code"]
        constraints = [
            models.UniqueConstraint(fields=["code"], name="unique_project_code"),
        ]

    def __str__(self) -> str:
        return f"{self.code} {self.name}"


class ProjectAssignment(models.Model):
    """A Consultant's placement on a Project for a date range (CONTEXT.md, Assignment).

    Ending an assignment sets `end_date`; rows are never deleted, so history
    stays visible (docs/ASSUMPTIONS.md, A14).
    """

    project = models.ForeignKey(
        Project, on_delete=models.PROTECT, related_name="assignments"
    )
    consultant = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="assignments",
    )
    start_date = models.DateField()
    end_date = models.DateField(null=True, blank=True)
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="+",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["project__code", "consultant__username"]
        constraints = [
            models.UniqueConstraint(
                fields=["project", "consultant"],
                name="unique_assignment_per_project_consultant",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.consultant} on {self.project.code}"
