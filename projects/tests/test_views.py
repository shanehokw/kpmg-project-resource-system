"""Project pages: role gates, scoping and assignment forms."""

from http import HTTPStatus

import pytest
from django.urls import reverse

from projects.models import Project, ProjectAssignment


@pytest.mark.django_db
def test_manager_lists_only_own_projects(client, manager, project, other_project):
    client.force_login(manager)

    response = client.get(reverse("projects:list"))

    assert list(response.context["page"].object_list) == [project]


@pytest.mark.django_db
def test_other_managers_project_detail_gets_404(client, manager, other_project):
    client.force_login(manager)

    response = client.get(reverse("projects:detail", args=[other_project.pk]))

    assert response.status_code == HTTPStatus.NOT_FOUND


@pytest.mark.django_db
def test_consultant_opening_project_list_gets_403(client, consultant):
    client.force_login(consultant)

    response = client.get(reverse("projects:list"))

    assert response.status_code == HTTPStatus.FORBIDDEN


@pytest.mark.django_db
def test_manager_cannot_open_new_project_page(client, manager):
    client.force_login(manager)

    response = client.get(reverse("projects:new"))

    assert response.status_code == HTTPStatus.FORBIDDEN


@pytest.mark.django_db
def test_administrator_duplicate_code_shows_error_on_code_field(
    client, administrator, manager, project, project_start
):
    client.force_login(administrator)

    response = client.post(
        reverse("projects:new"),
        {
            "code": project.code,
            "name": "Another",
            "client": "Client C",
            "manager": manager.pk,
            "start_date": project_start.isoformat(),
        },
    )

    assert response.status_code == HTTPStatus.OK
    assert response.context["form"].errors["code"]
    assert Project.objects.count() == 1


@pytest.mark.django_db
def test_administrator_deactivates_project(client, administrator, project):
    client.force_login(administrator)

    response = client.post(
        reverse("projects:edit", args=[project.pk]),
        {
            "name": project.name,
            "client": project.client,
            "manager": project.manager.pk,
            "start_date": project.start_date.isoformat(),
        },
    )

    project.refresh_from_db()
    assert response.status_code == HTTPStatus.FOUND
    assert not project.is_active


@pytest.mark.django_db
def test_manager_assigns_consultant_to_own_project(
    client, manager, consultant, project, project_start
):
    client.force_login(manager)

    response = client.post(
        reverse("projects:add_assignment", args=[project.pk]),
        {"consultant": consultant.pk, "start_date": project_start.isoformat()},
    )

    assert response.status_code == HTTPStatus.FOUND
    assert ProjectAssignment.objects.filter(
        project=project, consultant=consultant, assigned_by=manager
    ).exists()


@pytest.mark.django_db
def test_assignment_before_project_start_shows_error(
    client, manager, consultant, project, project_start
):
    client.force_login(manager)

    response = client.post(
        reverse("projects:add_assignment", args=[project.pk]),
        {
            "consultant": consultant.pk,
            "start_date": project_start.replace(year=project_start.year - 1),
        },
    )

    assert response.status_code == HTTPStatus.OK
    assert response.context["assignment_form"].errors["start_date"]
    assert not ProjectAssignment.objects.exists()
