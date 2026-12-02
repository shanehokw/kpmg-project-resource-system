import pytest
from django.core.management import CommandError, call_command

from accounts.models import User, UserRole
from audit.models import AuditChannel, AuditEvent
from projects.models import Project, ProjectAssignment
from timesheets.models import Timesheet, TimesheetStatus

DEMO_PASSWORD = "demo-password-for-tests-41"


@pytest.fixture
def demo_password(monkeypatch):
    monkeypatch.setenv("DEMO_PASSWORD", DEMO_PASSWORD)


@pytest.mark.django_db
def test_seed_demo_creates_every_role_and_status(demo_password):
    call_command("seed_demo")

    roles = list(User.objects.values_list("role", flat=True))
    assert roles.count(UserRole.ADMIN) == 1
    assert roles.count(UserRole.PM) == 2
    assert roles.count(UserRole.CONSULTANT) == 4
    assert User.objects.get(role=UserRole.ADMIN).is_superuser
    assert User.objects.get(username="consultant.chen").check_password(DEMO_PASSWORD)
    assert Project.objects.count() == 3
    assert ProjectAssignment.objects.filter(end_date__isnull=False).exists()
    assert set(Timesheet.objects.values_list("status", flat=True)) == set(
        TimesheetStatus.values
    )
    assert set(AuditEvent.objects.values_list("channel", flat=True)) == {
        AuditChannel.CLI
    }


@pytest.mark.django_db
def test_seed_demo_second_run_changes_nothing(demo_password):
    call_command("seed_demo")
    event_count = AuditEvent.objects.count()

    call_command("seed_demo")

    assert AuditEvent.objects.count() == event_count


@pytest.mark.django_db
def test_seed_demo_without_password_raises(monkeypatch):
    monkeypatch.delenv("DEMO_PASSWORD", raising=False)

    with pytest.raises(CommandError, match="DEMO_PASSWORD"):
        call_command("seed_demo")

    assert not User.objects.exists()
