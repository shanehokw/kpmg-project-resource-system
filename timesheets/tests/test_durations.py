"""Duration parsing and display (PLAN.md test 7, ADR 0007)."""

import pytest

from timesheets.durations import (
    MAX_MINUTES_PER_DAY,
    MESSAGE_INVALID_FORMAT,
    MESSAGE_NOT_POSITIVE,
    MESSAGE_OVER_ONE_DAY,
    MESSAGE_PARTIAL_MINUTE,
    MESSAGE_REPEATED_UNIT,
    InvalidDurationError,
    format_duration,
    parse_duration,
    validate_entry_minutes,
)


@pytest.mark.parametrize(
    ("text", "expected_minutes"),
    [
        ("30m", 30),
        ("2.5h", 150),
        (".5h", 30),
        ("4h30m", 270),
        ("4h 30m", 270),
        ("4H30M", 270),
        ("  4h   30m  ", 270),
        ("30m 4h", 270),
        ("1d", 480),
        ("1d 2h", 600),
        ("1.5d", 720),
        ("0.1h", 6),
        ("0h", 0),
    ],
)
def test_parse_duration_valid_text_returns_minutes(text, expected_minutes):
    assert parse_duration(text) == expected_minutes


@pytest.mark.parametrize(
    ("text", "expected_message"),
    [
        ("2.5", MESSAGE_INVALID_FORMAT),
        ("8", MESSAGE_INVALID_FORMAT),
        ("", MESSAGE_INVALID_FORMAT),
        ("   ", MESSAGE_INVALID_FORMAT),
        ("abc", MESSAGE_INVALID_FORMAT),
        ("4hours", MESSAGE_INVALID_FORMAT),
        ("4h30", MESSAGE_INVALID_FORMAT),
        ("-1h", MESSAGE_INVALID_FORMAT),
        ("1w", MESSAGE_INVALID_FORMAT),
        ("4,5h", MESSAGE_INVALID_FORMAT),
        ("1h" * 21, MESSAGE_INVALID_FORMAT),
        ("4h 2h", MESSAGE_REPEATED_UNIT),
        ("0.33h", MESSAGE_PARTIAL_MINUTE),
        ("1.5m", MESSAGE_PARTIAL_MINUTE),
    ],
)
def test_parse_duration_invalid_text_raises(text, expected_message):
    with pytest.raises(InvalidDurationError) as error:
        parse_duration(text)

    assert str(error.value) == expected_message


@pytest.mark.parametrize("minutes", [1, 480, MAX_MINUTES_PER_DAY])
def test_validate_entry_minutes_in_range_passes(minutes):
    validate_entry_minutes(minutes)


@pytest.mark.parametrize(
    ("minutes", "expected_message"),
    [
        (0, MESSAGE_NOT_POSITIVE),
        (-30, MESSAGE_NOT_POSITIVE),
        (MAX_MINUTES_PER_DAY + 1, MESSAGE_OVER_ONE_DAY),
    ],
)
def test_validate_entry_minutes_out_of_range_raises(minutes, expected_message):
    with pytest.raises(InvalidDurationError, match=expected_message):
        validate_entry_minutes(minutes)


def test_validate_entry_minutes_rejects_parsed_25_hours():
    with pytest.raises(InvalidDurationError, match=MESSAGE_OVER_ONE_DAY):
        validate_entry_minutes(parse_duration("3d 1h"))


@pytest.mark.parametrize(
    ("minutes", "expected_text"),
    [
        (0, "0m"),
        (45, "45m"),
        (60, "1h"),
        (270, "4h 30m"),
        (480, "8h"),
        (MAX_MINUTES_PER_DAY, "24h"),
    ],
)
def test_format_duration_minutes_returns_display_text(minutes, expected_text):
    assert format_duration(minutes) == expected_text


@pytest.mark.parametrize("text", ["4h 30m", "8h", "45m", "1h"])
def test_format_duration_output_parses_back(text):
    assert format_duration(parse_duration(text)) == text
