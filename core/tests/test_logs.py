"""Request IDs, key=value log lines and the audit log line."""

import logging
from http import HTTPStatus

import pytest
from django.db import transaction
from django.urls import reverse

from audit.models import AuditChannel, AuditEntityType, AuditEventType
from audit.services import record_event
from core.logs import (
    KeyValueFormatter,
    RequestIdFilter,
    choose_request_id,
    get_request_id,
    use_request_id,
)

HEADER = "X-Request-ID"


def make_record(message: str, **extra) -> logging.LogRecord:
    record = logging.LogRecord("test", logging.INFO, __file__, 1, message, (), None)
    record.__dict__.update(extra)
    return record


def format_record(record: logging.LogRecord) -> str:
    RequestIdFilter().filter(record)
    return KeyValueFormatter().format(record)


@pytest.mark.parametrize("incoming", [None, "", "a" * 65, "bad id", "x\nevent=forged"])
def test_missing_or_unsafe_incoming_id_is_replaced(incoming):
    request_id = choose_request_id(incoming)

    assert request_id != incoming
    assert len(request_id) == 32


def test_well_formed_incoming_id_is_kept():
    assert choose_request_id("trace-41.a_b") == "trace-41.a_b"


def test_line_has_request_id_and_quotes_values_with_spaces():
    with use_request_id("abc123"):
        line = format_record(
            make_record("x", fields={"event": "demo", "path": "/a b", "empty": ""})
        )

    assert "level=INFO logger=test request_id=abc123 event=demo" in line
    assert 'path="/a b" empty=""' in line
    assert get_request_id() is None


def test_plain_message_is_quoted_on_one_line():
    line = format_record(make_record('Not Found: /x\nlevel=ERROR "forged"'))

    assert "request_id=- " in line
    assert "\n" not in line
    assert 'message="Not Found: /x\\nlevel=ERROR \\"forged\\""' in line


@pytest.mark.django_db
def test_response_has_request_id_header_and_logs_request(client, consultant, caplog):
    client.force_login(consultant)

    with caplog.at_level(logging.INFO, logger="core.middleware"):
        response = client.get(reverse("timesheets:dashboard"), {"q": "secret"})

    request_id = response[HEADER]
    record = next(r for r in caplog.records if r.name == "core.middleware")
    assert record.fields["event"] == "http.request"
    assert record.fields["status"] == HTTPStatus.OK
    assert record.fields["user_id"] == consultant.pk
    assert "secret" not in str(record.fields)
    assert len(request_id) == 32
    assert get_request_id() is None


@pytest.mark.django_db
def test_incoming_request_id_is_echoed(client, consultant):
    client.force_login(consultant)

    response = client.get(
        reverse("timesheets:dashboard"), headers={HEADER: "upstream-7"}
    )

    assert response[HEADER] == "upstream-7"


@pytest.mark.django_db
def test_api_error_body_has_the_request_id(client):
    response = client.get(reverse("api:my_projects"))

    assert response.status_code == HTTPStatus.UNAUTHORIZED
    assert response.json()["error"]["request_id"] == response[HEADER]


@pytest.mark.django_db
def test_error_response_logs_one_warning_with_the_request_id(client, caplog):
    with caplog.at_level(logging.INFO):
        response = client.get(reverse("api:my_projects"))

    warnings = [r for r in caplog.records if r.levelno >= logging.WARNING]
    assert len(warnings) == 1
    assert warnings[0].name == "core.middleware"
    assert warnings[0].fields["status"] == response.status_code


@pytest.mark.django_db
def test_audit_event_logs_after_commit_without_data(
    consultant, caplog, django_capture_on_commit_callbacks
):
    with (
        caplog.at_level(logging.INFO, logger="audit.services"),
        django_capture_on_commit_callbacks(execute=True),
        transaction.atomic(),
    ):
        record_event(
            actor=consultant,
            event_type=AuditEventType.TIMESHEET_SUBMITTED,
            entity_type=AuditEntityType.TIMESHEET,
            entity_id=12,
            channel=AuditChannel.API,
            data={"note": "private note text"},
        )

    record = next(r for r in caplog.records if r.name == "audit.services")
    assert record.fields == {
        "event": "timesheet.submitted",
        "entity_type": "TIMESHEET",
        "entity_id": "12",
        "actor_id": consultant.pk,
        "channel": "API",
    }
    assert "private note text" not in caplog.text


@pytest.mark.django_db
def test_rolled_back_audit_event_is_not_logged(
    consultant, caplog, django_capture_on_commit_callbacks
):
    with (
        caplog.at_level(logging.INFO, logger="audit.services"),
        django_capture_on_commit_callbacks(execute=True) as callbacks,
    ):
        with pytest.raises(RuntimeError), transaction.atomic():
            record_event(
                actor=consultant,
                event_type=AuditEventType.TIMESHEET_SUBMITTED,
                entity_type=AuditEntityType.TIMESHEET,
                entity_id=12,
                channel=AuditChannel.UI,
            )
            raise RuntimeError

    assert callbacks == []
    assert not [r for r in caplog.records if r.name == "audit.services"]
