import pytest

from accounts.models import User, UserRole


def test_new_user_defaults_to_consultant_role():
    user = User(username="new.person")

    assert user.role == UserRole.CONSULTANT
    assert user.is_consultant


@pytest.mark.django_db
def test_create_superuser_assigns_administrator_role():
    superuser = User.objects.create_superuser(
        username="ops", email="ops@example.com", password="unused-test-password"
    )

    assert superuser.role == UserRole.ADMIN
    assert superuser.is_superuser


@pytest.mark.parametrize(
    ("role", "expected_flags"),
    [
        (UserRole.ADMIN, (True, False, False)),
        (UserRole.PM, (False, True, False)),
        (UserRole.CONSULTANT, (False, False, True)),
    ],
)
def test_role_flags_match_role(role, expected_flags):
    user = User(username="someone", role=role)

    assert (
        user.is_administrator,
        user.is_project_manager,
        user.is_consultant,
    ) == expected_flags
