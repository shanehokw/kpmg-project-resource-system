# AGENTS.md

Development conventions and instructions for anyone working in this repository, including AI coding assistants.

## Before changing code

- Use the domain terms in [CONTEXT.md](CONTEXT.md) for names in code, docs and commit messages.
- Check [docs/PLAN.md](docs/PLAN.md) for scope, business rules and build order. Work outside the plan needs the developer's agreement first.
- Read the relevant ADR in [docs/adr/](docs/adr/) before changing architecture, authentication, auditing, status codes or duration handling.

## Where code goes

- Every business rule and every write lives in the app's `services.py`; shared reads live in `selectors.py`; record scoping uses `visible_to(user)` (ADR 0001).
- Template views, forms, serializers and API views stay thin: parse input, call a service or selector, render the result.
- Every service that changes data calls `record_event(...)` in the same transaction (ADR 0005).
- Changes to data go through services, which also covers management commands and seed data.

## Development conventions

- Create migration files with `makemigrations`; the developer applies them.
- Keep secrets in environment variables; add new ones to `.env.example` with a placeholder value.

### Branches

| Branch | Purpose |
|---|---|
| `main` | Matches the latest release. Receives merges from `release/*` only. |
| `dev` | Integration branch |
| `feature/<slug>`, `fix/<slug>`, `docs/<slug>`, `chore/<slug>` | One per change, cut from `dev`, merged into `dev` by pull request |
| `release/x.y.z` | Cut from `dev` at a milestone; fixes and docs only; merged into `main`, then back into `dev`; kept as a record |

Pull requests are merged by the repository owner once CI is green.

### Commits

[Conventional Commits](https://www.conventionalcommits.org/): `type(scope): subject`.

- Types: `feat`, `fix`, `docs`, `test`, `refactor`, `chore`, `ci`.
- Scope is optional and names the app or area, e.g. `feat(timesheets): add submit service`.
- Subject in the imperative mood, 72 characters or fewer.

### Pull requests

Use the template in `.github/pull_request_template.md`: summary, linked plan section or ADR, how it was tested, and the checklist.

### Code style

- `ruff format` and `ruff check` (rules `E`, `F`, `I`, `B`, `UP`, `DJ`), configured in `pyproject.toml`.
- `pre-commit` runs ruff plus whitespace, merge-conflict and private-key checks. Install once with `pre-commit install`.
- `.editorconfig` sets whitespace and line endings.
- Type hints on every service and selector signature.
- Dependencies pinned to exact versions in `requirements.txt` and `requirements-dev.txt`.

### Code layout

Each Django app uses the same files:

| File | Holds |
|---|---|
| `models.py` | Models and queryset methods such as `visible_to(user)` |
| `services.py` | Every write and every business rule |
| `selectors.py` | Reads shared by the UI and the API |
| `views.py`, `forms.py`, `urls.py` | Template UI: input handling and rendering only |
| `templates/<app>/` | Templates |
| `tests/` | Tests for the app |

The `api` app holds serializers, API views, permission classes and the exception handler. It calls the same services and selectors as the template views.

### Naming

- Functions and methods are named `verb_noun` wherever possible: `submit_timesheet`, `parse_duration`, `record_event`, `list_pending_timesheets`, `format_duration`.
- Services take keyword-only arguments, actor first: `submit_timesheet(*, actor, timesheet, channel)`. They raise domain exceptions and never return HTTP responses.
- Booleans read as a question: `is_active`, `has_pending_timesheets`, `can_approve`.
- A leading underscore marks a module-private helper that other modules must not import, such as the regular-expression pieces in `timesheets/durations.py`. Everything without one is part of the module's interface.
- No magic strings or numbers. A fixed set of values is an enum (`TimesheetStatus.SUBMITTED`, `AuditEventType.TIMESHEET_APPROVED`, `ErrorCode.DUPLICATE_TIMESHEET`); any other repeated or meaningful literal is a module-level `UPPER_SNAKE_CASE` constant (`MINUTES_PER_WORKDAY = 480`, `MAX_MINUTES_PER_DAY = 1440`). Constants live in the module that owns the concept; shared ones in that app's `constants.py`.
- URL names are namespaced: `timesheets:detail`.
- Audit event types are `entity.past_tense_verb`: `timesheet.approved`.
- Domain terms follow [CONTEXT.md](CONTEXT.md).

### Database columns

- A column with a fixed set of values is an enum: a Django `TextChoices` class passed as `choices=`. Examples: `Timesheet.status`, `User.role`, `AuditEvent.channel`, `AuditEvent.event_type`.
- Value rules (allowed enum values, duration limits, Monday week start, date ranges, required rejection reason) are enforced in code: services, forms and serializers. The database has no `CheckConstraint`s.
- Uniqueness is enforced in the database with `UniqueConstraint`, because a code-only check can lose a race between two concurrent requests. Services also check first, so users get a clear error message instead of an `IntegrityError`.
- Enum values are stored as uppercase strings (`SUBMITTED`); the label is what the UI shows (`Submitted`). Audit event types are the exception: dotted `entity.past_tense_verb` values (`timesheet.approved`), so they group by entity.
- Durations are integer minutes (`duration_minutes`); dates and times use `DateField` and timezone-aware `DateTimeField`.

### Tests

- pytest with pytest-django; shared fixtures in `conftest.py`.
- Test names describe behaviour and outcome: `test_<behaviour>_<expected>`.

## Keeping docs current

- New assumption or limitation: add it to [docs/ASSUMPTIONS.md](docs/ASSUMPTIONS.md).
- New domain term: add it to [CONTEXT.md](CONTEXT.md).
- Decision that is hard to reverse, surprising and a real trade-off: propose an ADR using the process in the [README](README.md#architecture-decision-records).
