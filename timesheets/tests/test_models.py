import datetime

import pytest
from django.db import IntegrityError

from accounts.models import User, UserRole
from projects.models import Project
from timesheets.models import Timesheet, TimesheetEntry, TimesheetStatus

WEEK_START = datetime.date(2026, 11, 23)
MINUTES_IN_EIGHT_HOURS = 480


@pytest.fixture
def timesheet():
    manager = User.objects.create_user(username="pm", role=UserRole.PM)
    consultant = User.objects.create_user(username="consultant")
    project = Project.objects.create(
        code="ALPHA",
        name="Alpha rollout",
        client="Client A",
        manager=manager,
        start_date=datetime.date(2026, 11, 2),
    )
    return Timesheet.objects.create(
        consultant=consultant, project=project, week_start=WEEK_START
    )


@pytest.mark.django_db
def test_new_timesheet_starts_as_draft(timesheet):
    assert timesheet.status == TimesheetStatus.DRAFT


@pytest.mark.django_db
def test_second_timesheet_for_same_week_rejected_by_database(timesheet):
    with pytest.raises(IntegrityError):
        Timesheet.objects.create(
            consultant=timesheet.consultant,
            project=timesheet.project,
            week_start=WEEK_START,
        )


@pytest.mark.django_db
def test_deleting_timesheet_removes_its_entries(timesheet):
    TimesheetEntry.objects.create(
        timesheet=timesheet, date=WEEK_START, duration_minutes=MINUTES_IN_EIGHT_HOURS
    )

    timesheet.delete()

    assert not TimesheetEntry.objects.exists()
