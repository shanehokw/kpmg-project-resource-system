"""OpenAPI schema and Swagger UI (drf-spectacular)."""

from http import HTTPStatus

import pytest
from django.core.management import call_command
from django.urls import reverse

from api.serializers import TimesheetCreateSerializer

API_PATHS = [
    "/api/v1/me/projects/",
    "/api/v1/me/timesheets/",
    "/api/v1/me/pending-timesheets/",
    "/api/v1/projects/",
    "/api/v1/timesheets/",
    "/api/v1/timesheets/{timesheet_id}/",
    "/api/v1/projects/{project_id}/timesheets/",
    "/api/v1/timesheets/{timesheet_id}/approve/",
    "/api/v1/timesheets/{timesheet_id}/reject/",
]


def test_schema_is_valid_with_no_warnings(tmp_path):
    # Fails on any warning, such as a view whose shapes cannot be described.
    call_command(
        "spectacular",
        "--validate",
        "--fail-on-warn",
        "--file",
        str(tmp_path / "schema.yaml"),
    )


@pytest.mark.django_db
def test_schema_lists_every_endpoint_without_sign_in(client):
    response = client.get(reverse("api:schema"), {"format": "json"})

    assert response.status_code == HTTPStatus.OK
    schema = response.json()
    assert sorted(schema["paths"]) == sorted(API_PATHS)
    assert "tokenAuth" in schema["components"]["securitySchemes"]
    approve = schema["paths"]["/api/v1/timesheets/{timesheet_id}/approve/"]["post"]
    assert {"200", "401", "403", "404", "409"} <= set(approve["responses"])


@pytest.mark.django_db
def test_swagger_ui_loads_without_sign_in(client):
    response = client.get(reverse("api:docs"))

    assert response.status_code == HTTPStatus.OK
    assert "swagger-ui-dist@5.17.14" in response.content.decode()


@pytest.mark.django_db
def test_create_serializer_without_user_accepts_no_project(project):
    serializer = TimesheetCreateSerializer(
        data={"project_id": project.pk, "week_start": "2026-11-23", "entries": []}
    )

    assert not serializer.is_valid()
    assert "project_id" in serializer.errors
