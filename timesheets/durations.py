"""Parsing and display of Durations (CONTEXT.md, Duration; ADR 0007).

A Duration is written with units: `d` (a workday of eight hours), `h` and `m`,
in any case, with optional spaces and decimals, such as `1d`, `4h30m`,
`4H 30M`, `2.5h` or `30m`. A bare number is rejected because it could mean
hours or days. Durations are stored as whole minutes.

These are pure functions with no Django dependency. The form field and the API
serializer field both wrap them, so the UI and the API accept exactly the same
input.
"""

import re
from decimal import Decimal
from enum import StrEnum

from core.exceptions import ErrorCode, RuleViolation

MINUTES_PER_HOUR = 60
HOURS_PER_WORKDAY = 8
MINUTES_PER_WORKDAY = HOURS_PER_WORKDAY * MINUTES_PER_HOUR
HOURS_PER_DAY = 24
MAX_MINUTES_PER_DAY = HOURS_PER_DAY * MINUTES_PER_HOUR
# Input limit for the form and serializer fields: long enough for any sensible
# Duration ("1d 7h 59m"), short enough that the parser never sees very long text.
DURATION_TEXT_MAX_LENGTH = 32


class DurationUnit(StrEnum):
    DAY = "d"
    HOUR = "h"
    MINUTE = "m"


MINUTES_PER_UNIT = {
    DurationUnit.DAY: MINUTES_PER_WORKDAY,
    DurationUnit.HOUR: MINUTES_PER_HOUR,
    DurationUnit.MINUTE: 1,
}

_UNIT_LETTERS = "".join(unit.value for unit in DurationUnit)
_NUMBER_PATTERN = r"(?:\d+(?:\.\d+)?|\.\d+)"
_PART_PATTERN = rf"({_NUMBER_PATTERN})\s*([{_UNIT_LETTERS}])"
_PART = re.compile(_PART_PATTERN, re.IGNORECASE)
_WHOLE_DURATION = re.compile(rf"\s*(?:{_PART_PATTERN}\s*)+", re.IGNORECASE)

FORMAT_HINT = "such as 1d, 4h30m, 2.5h or 30m"
MESSAGE_INVALID_FORMAT = f"Enter a duration with units, {FORMAT_HINT}."
MESSAGE_REPEATED_UNIT = "Use each unit (d, h, m) at most once."
MESSAGE_PARTIAL_MINUTE = "The duration must come to a whole number of minutes."
MESSAGE_NOT_POSITIVE = "The duration must be more than zero."
MESSAGE_OVER_ONE_DAY = "One entry cannot be more than 24 hours."


class InvalidDurationError(RuleViolation, ValueError):
    """Raised when a Duration cannot be parsed or is out of range.

    The message is written for the person who typed the value. It is a
    RuleViolation (400) for services and views, and a ValueError so form and
    serializer fields can treat it like any other bad value.
    """

    default_code = ErrorCode.INVALID_DURATION


def parse_duration(text: str) -> int:
    """Return the number of minutes in a Duration such as `4h30m`.

    Raises InvalidDurationError for anything that is not a well-formed
    Duration. Range checks are separate: see `validate_entry_minutes`.
    """
    if not _WHOLE_DURATION.fullmatch(text):
        raise InvalidDurationError(MESSAGE_INVALID_FORMAT)

    seen_units: set[DurationUnit] = set()
    total_minutes = Decimal(0)
    for match in _PART.finditer(text):
        amount, unit_letter = match.groups()
        unit = DurationUnit(unit_letter.lower())
        if unit in seen_units:
            raise InvalidDurationError(MESSAGE_REPEATED_UNIT)
        seen_units.add(unit)
        total_minutes += Decimal(amount) * MINUTES_PER_UNIT[unit]

    if total_minutes != total_minutes.to_integral_value():
        raise InvalidDurationError(MESSAGE_PARTIAL_MINUTE)
    return int(total_minutes)


def validate_entry_minutes(minutes: int) -> None:
    """Check that one Entry's minutes are more than zero and at most 24 hours."""
    if minutes <= 0:
        raise InvalidDurationError(MESSAGE_NOT_POSITIVE)
    if minutes > MAX_MINUTES_PER_DAY:
        raise InvalidDurationError(MESSAGE_OVER_ONE_DAY)


def format_duration(minutes: int) -> str:
    """Return minutes as display text in hours and minutes, such as `4h 30m`."""
    hours, remaining_minutes = divmod(minutes, MINUTES_PER_HOUR)
    parts = []
    if hours:
        parts.append(f"{hours}{DurationUnit.HOUR}")
    if remaining_minutes or not parts:
        parts.append(f"{remaining_minutes}{DurationUnit.MINUTE}")
    return " ".join(parts)
