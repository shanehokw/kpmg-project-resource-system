"""User-management pages: Administrator only, rules shown on the form."""

from http import HTTPStatus

import pytest
from django.urls import reverse
from rest_framework.authtoken.models import Token

from accounts.models import User, UserRole

STRONG_PASSWORD = "correct-horse-battery-41"


def build_new_user(**overrides) -> dict[str, str]:
    data = {
        "username": "consultant.new",
        "first_name": "New",
        "last_name": "Person",
        "email": "",
        "role": UserRole.CONSULTANT,
        "password1": STRONG_PASSWORD,
        "password2": STRONG_PASSWORD,
    }
    return {**data, **overrides}


@pytest.mark.django_db
def test_manager_opening_users_gets_403(client, manager):
    client.force_login(manager)

    response = client.get(reverse("accounts:list"))

    assert response.status_code == HTTPStatus.FORBIDDEN


@pytest.mark.django_db
def test_administrator_creates_user(client, administrator):
    client.force_login(administrator)

    response = client.post(reverse("accounts:new"), build_new_user())

    assert response.status_code == HTTPStatus.FOUND
    assert User.objects.get(username="consultant.new").check_password(STRONG_PASSWORD)


@pytest.mark.django_db
@pytest.mark.parametrize(
    "overrides",
    [
        {"password2": "something-else-41"},
        {"password1": "12345678", "password2": "12345678"},
    ],
)
def test_bad_password_shows_error_on_confirmation(client, administrator, overrides):
    client.force_login(administrator)

    response = client.post(reverse("accounts:new"), build_new_user(**overrides))

    assert response.status_code == HTTPStatus.OK
    assert response.context["form"].errors["password2"]
    assert not User.objects.filter(username="consultant.new").exists()


@pytest.mark.django_db
def test_locked_role_is_not_changed_by_post(
    client, administrator, consultant, assignment
):
    client.force_login(administrator)

    client.post(
        reverse("accounts:edit", args=[consultant.pk]),
        {"first_name": "Chen", "role": UserRole.PM},
    )

    consultant.refresh_from_db()
    assert consultant.role == UserRole.CONSULTANT
    assert consultant.first_name == "Chen"


@pytest.mark.django_db
def test_deactivated_user_loses_api_access(client, administrator, consultant):
    token = Token.objects.create(user=consultant)
    client.force_login(administrator)

    client.post(reverse("accounts:deactivate", args=[consultant.pk]))

    api_response = client.get(
        reverse("api:my_projects"), HTTP_AUTHORIZATION=f"Token {token.key}"
    )
    assert api_response.status_code == HTTPStatus.UNAUTHORIZED


@pytest.mark.django_db
def test_deactivating_manager_of_active_project_shows_message(
    client, administrator, manager, project
):
    client.force_login(administrator)

    response = client.post(
        reverse("accounts:deactivate", args=[manager.pk]), follow=True
    )

    manager.refresh_from_db()
    assert manager.is_active
    assert project.code in response.content.decode()


@pytest.mark.django_db
def test_api_token_page_shows_new_key_once_and_it_authenticates(client, consultant):
    client.force_login(consultant)

    response = client.post(reverse("api_token"))

    key = Token.objects.get(user=consultant).key
    assert response.status_code == HTTPStatus.OK
    assert key in response.content.decode()
    assert "no-store" in response["Cache-Control"]
    page = client.get(reverse("api_token"))
    assert key not in page.content.decode()
    api_response = client.get(
        reverse("api:my_projects"), HTTP_AUTHORIZATION=f"Token {key}"
    )
    assert api_response.status_code == HTTPStatus.OK


@pytest.mark.django_db
def test_regenerated_token_stops_old_key(client, manager):
    old_key = Token.objects.create(user=manager).key
    client.force_login(manager)

    client.post(reverse("api_token"))

    client.logout()
    response = client.get(
        reverse("api:my_projects"), HTTP_AUTHORIZATION=f"Token {old_key}"
    )
    assert response.status_code == HTTPStatus.UNAUTHORIZED


@pytest.mark.django_db
def test_api_token_page_needs_sign_in(client):
    response = client.get(reverse("api_token"))

    assert response.status_code == HTTPStatus.FOUND
    assert reverse("login") in response["Location"]
