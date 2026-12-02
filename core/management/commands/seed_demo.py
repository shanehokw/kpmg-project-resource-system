"""Create demo users, projects, assignments and timesheets in every status.

Every record is created through the services, so business rules apply and
each step records an audit event with channel CLI. Dates are relative to the
current week, so the data always looks recent.

Usage:
    DEMO_PASSWORD=... python manage.py seed_demo

The command does nothing if the demo Administrator already exists.
"""

import datetime
from dataclasses import dataclass

from django.core.exceptions import ImproperlyConfigured
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import User, UserRole
from accounts.services import create_user
from audit.models import AuditChannel
from config.env import read_env_str
from core.exceptions import DomainError
from projects.models import Project
from projects.services import assign_consultant, create_project, end_assignment
from timesheets.durations import MINUTES_PER_HOUR
from timesheets.models import Timesheet
from timesheets.services import (
    EntryInput,
    approve_timesheet,
    create_timesheet,
    reject_timesheet,
    submit_timesheet,
)
from timesheets.weeks import get_current_week_start

CHANNEL = AuditChannel.CLI
DEMO_PASSWORD_VARIABLE = "DEMO_PASSWORD"
WEEKS_OF_PROJECT_HISTORY = 12
WORKDAY_MINUTES = 8 * MINUTES_PER_HOUR
SHORT_DAY_MINUTES = 6 * MINUTES_PER_HOUR
PART_DAY_MINUTES = 2 * MINUTES_PER_HOUR

# A typical week, Monday to Friday, with notes on some days.
FULL_WEEK = (
    (WORKDAY_MINUTES, "Requirements workshop"),
    (WORKDAY_MINUTES, ""),
    (7 * MINUTES_PER_HOUR + 30, "Design review"),
    (WORKDAY_MINUTES, ""),
    (SHORT_DAY_MINUTES, "Status report"),
)
PART_WEEK = ((PART_DAY_MINUTES, "Cost model"), (PART_DAY_MINUTES, ""))


@dataclass(frozen=True)
class DemoUser:
    username: str
    first_name: str
    last_name: str
    role: UserRole
    is_superuser: bool = False


ADMINISTRATOR = DemoUser("admin.alex", "Alex", "Morgan", UserRole.ADMIN, True)
MANAGERS = (
    DemoUser("pm.priya", "Priya", "Nair", UserRole.PM),
    DemoUser("pm.ben", "Ben", "Okafor", UserRole.PM),
)
CONSULTANTS = (
    DemoUser("consultant.chen", "Chen", "Wei", UserRole.CONSULTANT),
    DemoUser("consultant.dana", "Dana", "Lim", UserRole.CONSULTANT),
    DemoUser("consultant.eli", "Eli", "Moreno", UserRole.CONSULTANT),
    DemoUser("consultant.fay", "Fay", "Tan", UserRole.CONSULTANT),
)


def _list_entries(
    week_start: datetime.date, days: tuple[tuple[int, str], ...]
) -> list[EntryInput]:
    return [
        EntryInput(
            date=week_start + datetime.timedelta(days=offset),
            minutes=minutes,
            note=note,
        )
        for offset, (minutes, note) in enumerate(days)
    ]


class Command(BaseCommand):
    help = "Create demo users, projects and timesheets in every status."

    def handle(self, *args, **options) -> None:
        try:
            password = read_env_str(DEMO_PASSWORD_VARIABLE)
        except ImproperlyConfigured as error:
            raise CommandError(
                f"Set {DEMO_PASSWORD_VARIABLE} in the environment or .env first."
            ) from error

        if User.objects.filter(username=ADMINISTRATOR.username).exists():
            self.stdout.write("Demo data already exists; nothing changed.")
            return

        try:
            with transaction.atomic():
                users = self._create_users(password)
                projects = self._create_projects(users)
                self._create_assignments(users, projects)
                self._create_timesheets(users, projects)
                self._end_assignments(users, projects)
        except DomainError as error:
            raise CommandError(f"Seeding stopped, nothing saved: {error}") from error

        self._report(users)

    # Steps

    def _create_users(self, password: str) -> dict[str, User]:
        administrator = self._create_user(None, ADMINISTRATOR, password)
        users = {ADMINISTRATOR.username: administrator}
        for demo_user in (*MANAGERS, *CONSULTANTS):
            users[demo_user.username] = self._create_user(
                administrator, demo_user, password
            )
        return users

    def _create_user(
        self, actor: User | None, demo_user: DemoUser, password: str
    ) -> User:
        return create_user(
            actor=actor,
            username=demo_user.username,
            password=password,
            role=demo_user.role,
            first_name=demo_user.first_name,
            last_name=demo_user.last_name,
            is_superuser=demo_user.is_superuser,
            channel=CHANNEL,
        )

    def _create_projects(self, users: dict[str, User]) -> dict[str, Project]:
        start_date = get_current_week_start() - datetime.timedelta(
            weeks=WEEKS_OF_PROJECT_HISTORY
        )
        details = (
            ("APOLLO", "Apollo data platform", "Northwind Bank", "pm.priya"),
            ("BOREAL", "Boreal cost review", "Harbour Logistics", "pm.priya"),
            ("CASCADE", "Cascade CRM rollout", "Summit Retail", "pm.ben"),
        )
        return {
            code: create_project(
                actor=users[ADMINISTRATOR.username],
                code=code,
                name=name,
                client=client,
                manager=users[manager],
                start_date=start_date,
                channel=CHANNEL,
            )
            for code, name, client, manager in details
        }

    def _create_assignments(
        self, users: dict[str, User], projects: dict[str, Project]
    ) -> None:
        placements = (
            ("APOLLO", "consultant.chen"),
            ("APOLLO", "consultant.dana"),
            ("BOREAL", "consultant.chen"),
            ("BOREAL", "consultant.eli"),
            ("CASCADE", "consultant.eli"),
            ("CASCADE", "consultant.fay"),
        )
        for code, consultant in placements:
            project = projects[code]
            assign_consultant(
                actor=project.manager,
                project=project,
                consultant=users[consultant],
                start_date=project.start_date,
                channel=CHANNEL,
            )

    def _create_timesheets(
        self, users: dict[str, User], projects: dict[str, Project]
    ) -> None:
        """At least one timesheet in each status, plus a resubmitted one."""
        this_week = get_current_week_start()

        def get_week(weeks_ago: int) -> datetime.date:
            return this_week - datetime.timedelta(weeks=weeks_ago)

        def record(consultant, code, weeks_ago, days=FULL_WEEK, submit=True):
            return create_timesheet(
                actor=users[consultant],
                project=projects[code],
                week_start=get_week(weeks_ago),
                entries=_list_entries(get_week(weeks_ago), days),
                submit=submit,
                channel=CHANNEL,
            )

        def approve(timesheet: Timesheet) -> None:
            approve_timesheet(
                actor=timesheet.project.manager, timesheet=timesheet, channel=CHANNEL
            )

        def reject(timesheet: Timesheet, reason: str) -> Timesheet:
            return reject_timesheet(
                actor=timesheet.project.manager,
                timesheet=timesheet,
                reason=reason,
                channel=CHANNEL,
            )

        # Chen: approved history, one awaiting a decision, one rejected, a draft.
        approve(record("consultant.chen", "APOLLO", 3))
        approve(record("consultant.chen", "APOLLO", 2))
        record("consultant.chen", "APOLLO", 1)
        reject(
            record("consultant.chen", "BOREAL", 1, days=PART_WEEK),
            "Please split the cost model hours by workstream in the notes.",
        )
        record("consultant.chen", "APOLLO", 0, days=FULL_WEEK[:1], submit=False)

        # Dana: rejected, corrected and resubmitted, then approved.
        resubmitted = reject(
            record("consultant.dana", "APOLLO", 2), "Wednesday hours look doubled."
        )
        submit_timesheet(
            actor=users["consultant.dana"], timesheet=resubmitted, channel=CHANNEL
        )
        approve(resubmitted)
        record("consultant.dana", "APOLLO", 1)

        # Eli: approved work on BOREAL before that assignment ended; a draft.
        approve(record("consultant.eli", "BOREAL", 5))
        record("consultant.eli", "CASCADE", 1, submit=False)

        # Fay: approved, and one awaiting Ben's decision.
        approve(record("consultant.fay", "CASCADE", 2))
        record("consultant.fay", "CASCADE", 1)

    def _end_assignments(
        self, users: dict[str, User], projects: dict[str, Project]
    ) -> None:
        """Eli rolled off BOREAL five weeks ago; the history stays visible."""
        assignment = projects["BOREAL"].assignments.get(
            consultant=users["consultant.eli"]
        )
        end_assignment(
            actor=projects["BOREAL"].manager,
            assignment=assignment,
            end_date=get_current_week_start() - datetime.timedelta(weeks=4, days=1),
            channel=CHANNEL,
        )

    def _report(self, users: dict[str, User]) -> None:
        self.stdout.write(self.style.SUCCESS("Demo data created."))
        self.stdout.write(
            f"Every account uses the password in {DEMO_PASSWORD_VARIABLE}:"
        )
        for user in users.values():
            superuser_note = ", superuser" if user.is_superuser else ""
            self.stdout.write(
                f"  {user.username:<18} {user.get_role_display()}{superuser_note}"
            )
