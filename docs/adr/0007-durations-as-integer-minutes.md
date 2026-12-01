# 0007. Durations stored as integer minutes; input requires a unit

Status: accepted
Date: 2026-12-01

Consultants type time in many forms: `1d`, `4h30m`, `2.5h`, `30m`. Storing decimal hours would round values such as 20 minutes, and accepting a bare `2.5` is ambiguous between hours and days.

Entries store `duration_minutes` as an integer. One pure function, `parse_duration(text) -> minutes`, accepts `d`, `h` and `m` units in any case and spacing (one day is eight hours) and rejects input without a unit. A Django form field and a DRF serializer field both wrap it, so the UI and the API accept exactly the same strings. API responses return both `minutes` and a display `duration` such as `4h 30m`.

## Considered options

- **`DecimalField` of hours.** Rejected: rounding, and minutes are the natural unit for the input forms above.
- **Django `DurationField`.** Rejected: it maps to a PostgreSQL `interval`, which works, but forms, constraints and API payloads would then deal in `timedelta` objects. An integer is simpler to validate, sum and serialise.

## Consequences

- Billing increments (for example 15 minutes) are not enforced; any whole minute is accepted.
