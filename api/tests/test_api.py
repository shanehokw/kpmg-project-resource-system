"""Integration API: authentication, role scope, errors (PLAN.md tests 3 and 5)."""

import datetime
from http import HTTPStatus

import pytest
from django.urls import reverse
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from audit.models import AuditChannel, AuditEvent, AuditEventType
from core.exceptions import ErrorCode
from projects.models import Project
from timesheets.durations import DURATION_TEXT_MAX_LENGTH
from timesheets.models import Timesheet, TimesheetStatus
from timesheets.services import EntryInput, create_timesheet, reject_timesheet

EIGHT_HOURS = 480
SIXTEEN_HOURS = 960


def make_client(user) -> APIClient:
    """An API client that sends the user's token, as an integration would."""
    client = APIClient()
    token, _ = Token.objects.get_or_create(user=user)
    client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
    return client


def build_payload(project, week_start: datetime.date, *durations, submit=True):
    return {
        "project_id": project.pk,
        "week_start": week_start.isoformat(),
        "submit": submit,
        "entries": [
            {
                "date": (week_start + datetime.timedelta(days=offset)).isoformat(),
                "duration": duration,
            }
            for offset, duration in enumerate(durations)
        ],
    }


@pytest.fixture
def submitted(consultant, project, assignment, last_week_start) -> Timesheet:
    return create_timesheet(
        actor=consultant,
        project=project,
        week_start=last_week_start,
        entries=[EntryInput(date=last_week_start, minutes=EIGHT_HOURS)],
        submit=True,
        channel=AuditChannel.UI,
    )


def approve_url(timesheet) -> str:
    return reverse("api:approve_timesheet", args=[timesheet.pk])


# Authentication


@pytest.mark.django_db
@pytest.mark.parametrize("authorization", [None, "Token not-a-real-token"])
def test_request_without_valid_token_gets_401_error_body(client, authorization):
    headers = {"HTTP_AUTHORIZATION": authorization} if authorization else {}

    response = client.get(reverse("api:my_projects"), **headers)

    assert response.status_code == HTTPStatus.UNAUTHORIZED
    assert response.json()["error"]["code"] == ErrorCode.NOT_AUTHENTICATED


# GET /me/projects/


@pytest.mark.django_db
def test_consultant_lists_assigned_projects(consultant, project, assignment):
    response = make_client(consultant).get(reverse("api:my_projects"))

    assert response.status_code == HTTPStatus.OK
    assert [item["code"] for item in response.json()] == [project.code]


@pytest.mark.django_db
def test_manager_listing_my_projects_gets_403(manager):
    response = make_client(manager).get(reverse("api:my_projects"))

    assert response.status_code == HTTPStatus.FORBIDDEN
    assert response.json()["error"]["code"] == ErrorCode.NOT_ALLOWED


# POST /timesheets/


@pytest.mark.django_db
def test_create_submits_by_default_and_records_api_channel(
    consultant, project, assignment, last_week_start
):
    response = make_client(consultant).post(
        reverse("api:timesheets"),
        build_payload(project, last_week_start, "8h", "4h30m"),
        format="json",
    )

    body = response.json()
    assert response.status_code == HTTPStatus.CREATED
    assert body["status"] == TimesheetStatus.SUBMITTED
    assert body["total_minutes"] == 750
    assert [(e["minutes"], e["duration"]) for e in body["entries"]] == [
        (480, "8h"),
        (270, "4h 30m"),
    ]
    assert set(AuditEvent.objects.values_list("channel", flat=True)) == {
        AuditChannel.API
    }


@pytest.mark.django_db
@pytest.mark.parametrize(
    "duration", ["8", "abc", "25h", "1" * (DURATION_TEXT_MAX_LENGTH + 1) + "m"]
)
def test_create_with_invalid_duration_gets_400_with_field(
    consultant, project, assignment, last_week_start, duration
):
    response = make_client(consultant).post(
        reverse("api:timesheets"),
        build_payload(project, last_week_start, duration),
        format="json",
    )

    error = response.json()["error"]
    assert response.status_code == HTTPStatus.BAD_REQUEST
    assert error["code"] == ErrorCode.INVALID_INPUT
    assert error["fields"]["entries"]["0"]["duration"]
    assert not Timesheet.objects.exists()


@pytest.mark.django_db
def test_create_on_unassigned_project_gets_400_rule_violation(
    other_consultant, project, assignment, last_week_start
):
    """The consultant can see the project (ever assigned) but is not assigned now."""
    project.assignments.create(
        consultant=other_consultant,
        start_date=project.start_date,
        end_date=project.start_date,
        assigned_by=project.manager,
    )

    response = make_client(other_consultant).post(
        reverse("api:timesheets"),
        build_payload(project, last_week_start, "8h"),
        format="json",
    )

    error = response.json()["error"]
    assert response.status_code == HTTPStatus.BAD_REQUEST
    assert error["code"] == ErrorCode.RULE_VIOLATION
    assert error["details"] == {"date": last_week_start.isoformat()}


@pytest.mark.django_db
def test_create_on_unseen_project_gets_400_on_project_id(
    other_consultant, project, last_week_start
):
    response = make_client(other_consultant).post(
        reverse("api:timesheets"),
        build_payload(project, last_week_start, "8h"),
        format="json",
    )

    assert response.status_code == HTTPStatus.BAD_REQUEST
    assert "project_id" in response.json()["error"]["fields"]


@pytest.mark.django_db
def test_create_over_daily_cap_gets_400_with_date(
    consultant,
    project,
    other_project,
    assignment,
    other_assignment,
    last_week_start,
):
    create_timesheet(
        actor=consultant,
        project=other_project,
        week_start=last_week_start,
        entries=[EntryInput(date=last_week_start, minutes=SIXTEEN_HOURS)],
        channel=AuditChannel.UI,
    )

    response = make_client(consultant).post(
        reverse("api:timesheets"),
        build_payload(project, last_week_start, "10h"),
        format="json",
    )

    error = response.json()["error"]
    assert response.status_code == HTTPStatus.BAD_REQUEST
    assert error["details"] == {"date": last_week_start.isoformat()}
    assert error["fields"] == {"entries": [error["message"]]}


# Test 5: a duplicate week gets 409 with the existing timesheet's ID


@pytest.mark.django_db
def test_create_duplicate_week_gets_409_with_existing_id(consultant, submitted):
    response = make_client(consultant).post(
        reverse("api:timesheets"),
        build_payload(submitted.project, submitted.week_start, "8h"),
        format="json",
    )

    error = response.json()["error"]
    assert response.status_code == HTTPStatus.CONFLICT
    assert error["code"] == ErrorCode.DUPLICATE_TIMESHEET
    assert error["details"] == {
        "existing_id": submitted.pk,
        "status": TimesheetStatus.SUBMITTED,
    }


# GET /projects/


def list_project_codes(user, **params) -> list[str]:
    response = make_client(user).get(reverse("api:projects"), params)
    assert response.status_code == HTTPStatus.OK
    return [item["code"] for item in response.json()["results"]]


@pytest.mark.django_db
def test_manager_lists_only_own_projects(manager, project, other_project):
    assert list_project_codes(manager) == [project.code]


@pytest.mark.django_db
def test_administrator_lists_every_project_filtered_by_is_active(
    administrator, project, other_project, manager, project_start
):
    Project.objects.create(
        code="GAMMA",
        name="Gamma",
        client="Client C",
        manager=manager,
        start_date=project_start,
        is_active=False,
    )

    assert list_project_codes(administrator) == ["ALPHA", "BETA", "GAMMA"]
    assert list_project_codes(administrator, is_active="true") == ["ALPHA", "BETA"]
    assert list_project_codes(administrator, is_active="false") == ["GAMMA"]


@pytest.mark.django_db
def test_projects_with_invalid_is_active_gets_400(manager):
    response = make_client(manager).get(reverse("api:projects"), {"is_active": "maybe"})

    assert response.status_code == HTTPStatus.BAD_REQUEST
    assert "is_active" in response.json()["error"]["fields"]


@pytest.mark.django_db
def test_consultant_listing_projects_gets_403(consultant, project):
    response = make_client(consultant).get(reverse("api:projects"))

    assert response.status_code == HTTPStatus.FORBIDDEN


# GET /me/pending-timesheets/


@pytest.mark.django_db
def test_manager_lists_only_submitted_timesheets_on_own_projects(
    manager, other_manager, submitted, consultant, project, last_week_start
):
    create_timesheet(
        actor=consultant,
        project=project,
        week_start=last_week_start - datetime.timedelta(weeks=1),
        entries=[],
        submit=False,
        channel=AuditChannel.UI,
    )

    mine = make_client(manager).get(reverse("api:pending_timesheets")).json()
    others = make_client(other_manager).get(reverse("api:pending_timesheets")).json()

    assert [item["id"] for item in mine["results"]] == [submitted.pk]
    assert others["count"] == 0


@pytest.mark.django_db
@pytest.mark.parametrize("role", ["administrator", "consultant"])
def test_non_manager_listing_pending_timesheets_gets_403(request, role):
    user = request.getfixturevalue(role)

    response = make_client(user).get(reverse("api:pending_timesheets"))

    assert response.status_code == HTTPStatus.FORBIDDEN


# GET /projects/{id}/timesheets/


@pytest.mark.django_db
def test_manager_lists_project_timesheets_filtered_by_status(manager, submitted):
    url = reverse("api:project_timesheets", args=[submitted.project_id])

    submitted_page = make_client(manager).get(url, {"status": "SUBMITTED"}).json()
    approved_page = make_client(manager).get(url, {"status": "APPROVED"}).json()

    assert [item["id"] for item in submitted_page["results"]] == [submitted.pk]
    assert submitted_page["count"] == 1
    assert approved_page["count"] == 0


@pytest.mark.django_db
def test_other_manager_listing_project_timesheets_gets_404(other_manager, submitted):
    response = make_client(other_manager).get(
        reverse("api:project_timesheets", args=[submitted.project_id])
    )

    assert response.status_code == HTTPStatus.NOT_FOUND


@pytest.mark.django_db
def test_consultant_listing_project_timesheets_gets_403(consultant, submitted):
    response = make_client(consultant).get(
        reverse("api:project_timesheets", args=[submitted.project_id])
    )

    assert response.status_code == HTTPStatus.FORBIDDEN


# Test 3 and 4: approve and reject


@pytest.mark.django_db
def test_manager_approves_and_audit_records_api(manager, submitted):
    response = make_client(manager).post(approve_url(submitted))

    assert response.status_code == HTTPStatus.OK
    assert response.json()["status"] == TimesheetStatus.APPROVED
    assert AuditEvent.objects.get(
        event_type=AuditEventType.TIMESHEET_APPROVED
    ).channel == (AuditChannel.API)


@pytest.mark.django_db
def test_other_manager_approving_gets_404(other_manager, submitted):
    response = make_client(other_manager).post(approve_url(submitted))

    submitted.refresh_from_db()
    assert response.status_code == HTTPStatus.NOT_FOUND
    assert response.json()["error"]["code"] == ErrorCode.NOT_FOUND
    assert submitted.status == TimesheetStatus.SUBMITTED


@pytest.mark.django_db
def test_consultant_approving_own_timesheet_gets_403(consultant, submitted):
    response = make_client(consultant).post(approve_url(submitted))

    assert response.status_code == HTTPStatus.FORBIDDEN


@pytest.mark.django_db
def test_approving_twice_gets_409(manager, submitted):
    client = make_client(manager)
    client.post(approve_url(submitted))

    response = client.post(approve_url(submitted))

    assert response.status_code == HTTPStatus.CONFLICT
    assert response.json()["error"]["code"] == ErrorCode.INVALID_TRANSITION


@pytest.mark.django_db
@pytest.mark.parametrize("payload", [{}, {"reason": "   "}])
def test_reject_without_reason_gets_400_on_reason(manager, submitted, payload):
    response = make_client(manager).post(
        reverse("api:reject_timesheet", args=[submitted.pk]), payload, format="json"
    )

    assert response.status_code == HTTPStatus.BAD_REQUEST
    assert "reason" in response.json()["error"]["fields"]


@pytest.mark.django_db
def test_manager_rejects_with_reason(manager, submitted):
    response = make_client(manager).post(
        reverse("api:reject_timesheet", args=[submitted.pk]),
        {"reason": "Missing Friday"},
        format="json",
    )

    body = response.json()
    assert response.status_code == HTTPStatus.OK
    assert body["status"] == TimesheetStatus.REJECTED
    assert body["rejection_reason"] == "Missing Friday"


# PUT /timesheets/{id}/


def build_update(week_start: datetime.date, *durations, submit=True) -> dict:
    return {
        "submit": submit,
        "entries": [
            {
                "date": (week_start + datetime.timedelta(days=offset)).isoformat(),
                "duration": duration,
            }
            for offset, duration in enumerate(durations)
        ],
    }


@pytest.fixture
def rejected(manager, submitted) -> Timesheet:
    return reject_timesheet(
        actor=manager,
        timesheet=submitted,
        reason="Missing Tuesday",
        channel=AuditChannel.UI,
    )


@pytest.mark.django_db
def test_put_on_rejected_timesheet_resubmits_and_is_audited(consultant, rejected):
    """Test 5, second half: fixing a rejected timesheet over the API."""
    response = make_client(consultant).put(
        reverse("api:timesheet", args=[rejected.pk]),
        build_update(rejected.week_start, "8h", "7h30m"),
        format="json",
    )

    body = response.json()
    assert response.status_code == HTTPStatus.OK
    assert body["status"] == TimesheetStatus.SUBMITTED
    assert body["rejection_reason"] == ""
    assert body["total_minutes"] == 930
    api_events = AuditEvent.objects.filter(
        entity_id=str(rejected.pk), channel=AuditChannel.API
    ).order_by("pk")
    assert list(api_events.values_list("event_type", flat=True)) == [
        AuditEventType.TIMESHEET_UPDATED,
        AuditEventType.TIMESHEET_SUBMITTED,
    ]


@pytest.mark.django_db
def test_put_with_submit_false_keeps_rejected_status(consultant, rejected):
    response = make_client(consultant).put(
        reverse("api:timesheet", args=[rejected.pk]),
        build_update(rejected.week_start, "8h", submit=False),
        format="json",
    )

    assert response.status_code == HTTPStatus.OK
    assert response.json()["status"] == TimesheetStatus.REJECTED


@pytest.mark.django_db
def test_put_on_submitted_timesheet_gets_409(consultant, submitted):
    response = make_client(consultant).put(
        reverse("api:timesheet", args=[submitted.pk]),
        build_update(submitted.week_start, "8h"),
        format="json",
    )

    assert response.status_code == HTTPStatus.CONFLICT
    assert response.json()["error"]["code"] == ErrorCode.INVALID_TRANSITION


@pytest.mark.django_db
def test_put_on_other_consultants_timesheet_gets_404(other_consultant, rejected):
    response = make_client(other_consultant).put(
        reverse("api:timesheet", args=[rejected.pk]),
        build_update(rejected.week_start, "8h"),
        format="json",
    )

    assert response.status_code == HTTPStatus.NOT_FOUND


@pytest.mark.django_db
def test_put_by_manager_gets_403(manager, rejected):
    response = make_client(manager).put(
        reverse("api:timesheet", args=[rejected.pk]),
        build_update(rejected.week_start, "8h"),
        format="json",
    )

    assert response.status_code == HTTPStatus.FORBIDDEN


# GET /me/timesheets/


@pytest.mark.django_db
def test_my_timesheets_lists_only_own_and_filters_by_status(
    consultant, other_consultant, other_project, rejected, last_week_start
):
    other_project.assignments.create(
        consultant=other_consultant,
        start_date=other_project.start_date,
        assigned_by=other_project.manager,
    )
    create_timesheet(
        actor=other_consultant,
        project=other_project,
        week_start=last_week_start,
        entries=[EntryInput(date=last_week_start, minutes=EIGHT_HOURS)],
        channel=AuditChannel.UI,
    )
    client = make_client(consultant)

    everything = client.get(reverse("api:my_timesheets")).json()
    drafts = client.get(reverse("api:my_timesheets"), {"status": "DRAFT"}).json()

    assert [item["id"] for item in everything["results"]] == [rejected.pk]
    assert drafts["count"] == 0


@pytest.mark.django_db
def test_my_timesheets_with_unknown_status_gets_400(consultant):
    response = make_client(consultant).get(
        reverse("api:my_timesheets"), {"status": "LOST"}
    )

    assert response.status_code == HTTPStatus.BAD_REQUEST
    assert "status" in response.json()["error"]["fields"]
