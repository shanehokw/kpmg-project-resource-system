# Project Resource & Timesheet Management System — Plan

Source of truth for scope and design decisions. Assumptions and limitations live in [ASSUMPTIONS.md](ASSUMPTIONS.md); the reasoning behind key decisions lives in [adr/](adr/). The README draws from all three.

---

## 1. Roles and access

One role per user: `ADMIN`, `PM`, `CONSULTANT`. The role is separate from Django's `is_staff` / `is_superuser` flags.

| Role | Can see | Can do | Cannot |
|---|---|---|---|
| Administrator | All users, projects, assignments, timesheets | Create, edit, deactivate users; create, edit, deactivate projects; set a project's PM; assign and unassign consultants | Approve or reject timesheets |
| Project Manager | Projects where `project.manager == me`, their assignments and timesheets | Assign and unassign consultants on own projects; approve or reject SUBMITTED timesheets on own projects | See other PMs' projects; edit timesheet hours |
| Consultant | Own assignments and own timesheets | Create, edit, submit and resubmit own timesheets on assigned projects; delete own DRAFT timesheets | See other consultants' data; approve |
| Superuser (ops) | Read-only Django admin, including the audit log | Nothing via Django admin; writes only through the custom UI | — |

### Enforcement

| Layer | Responsibility |
|---|---|
| Views (template mixins/decorators, DRF permission classes) | Coarse role gates, early clean failures |
| `visible_to(user)` queryset methods on Project and Timesheet | Single record-level scoping rule, used by UI and API |
| Services | Final check of the actor's rights plus every business rule |

### Status code policy

| Situation | UI | API |
|---|---|---|
| Not authenticated | Redirect to login | `401` |
| Record outside `visible_to(user)` | `404` | `404` |
| Record visible, action not allowed for role | `403` | `403` |
| Wrong state (e.g. approve a DRAFT) or duplicate week | Error message | `409` |
| Invalid input | Form errors | `400` with field errors |

---

## 2. Data model

| Model | Key fields | Constraints |
|---|---|---|
| `User` (custom, before first migration) | `role` (enum), standard auth fields, `is_active` | — |
| `Project` | `code`, `name`, `client`, `manager` → User (PM), `start_date`, `end_date`, `is_active` | Unique `code`; manager must have role PM (service) |
| `ProjectAssignment` | `project`, `consultant`, `start_date`, `end_date` (nullable), `assigned_by` | Unique (`project`, `consultant`); consultant must have role CONSULTANT (service) |
| `Timesheet` | `consultant`, `project`, `week_start`, `status` (enum), `submitted_at`, `decided_by`, `decided_at`, `rejection_reason` | Unique (`consultant`, `project`, `week_start`); `week_start` is a Monday (service) |
| `TimesheetEntry` | `timesheet`, `date`, `duration_minutes`, `note` | Unique (`timesheet`, `date`); `0 < duration_minutes ≤ 1440` and date within the week (service) |
| `AuditEvent` | `actor` → User, `event_type` (enum), `entity_type` (enum), `entity_id`, `data` (JSON), `channel` (enum: `UI` / `API` / `CLI`), `created_at` | Append-only; indexes on (`entity_type`, `entity_id`) and `created_at` |

Uniqueness is a database `UniqueConstraint`; every other rule marked (service) is enforced in code, not by a database check (README, Database columns). All foreign keys use `on_delete=PROTECT`, except `TimesheetEntry.timesheet` (`CASCADE`), so deleting a DRAFT timesheet removes its entries. No hard deletes except a consultant's own DRAFT timesheet.

---

## 3. Timesheet lifecycle

```
DRAFT ──submit──▶ SUBMITTED ──approve──▶ APPROVED (locked)
  ▲                    │
  └──edit/resubmit── REJECTED (reason required)
```

| Transition | Who | Preconditions |
|---|---|---|
| create (DRAFT or straight to SUBMITTED) | Consultant | Assigned; project active; week is current or past; entry rules pass |
| edit | Consultant (owner) | Status DRAFT or REJECTED |
| submit / resubmit | Consultant (owner) | Status DRAFT or REJECTED; at least one entry |
| approve | Current PM of the project | Status SUBMITTED |
| reject | Current PM of the project | Status SUBMITTED; reason not empty |

Allowed transitions are a Python constant in `timesheets/services.py`, not a database table. Every transition function checks it before changing `status`; a transition not in the table raises `InvalidTransition` (`409`).

```python
ALLOWED_TRANSITIONS = {
    TimesheetStatus.DRAFT: {TimesheetStatus.SUBMITTED},
    TimesheetStatus.SUBMITTED: {TimesheetStatus.APPROVED, TimesheetStatus.REJECTED},
    TimesheetStatus.REJECTED: {TimesheetStatus.SUBMITTED},
    TimesheetStatus.APPROVED: set(),
}
```

Who may make each transition and its preconditions (table above) stay in the service functions. No state-machine library is used.

Decisions lock the row (`select_for_update`) so two concurrent decisions cannot both succeed; the second gets `409`.

---

## 4. Business rules (all in services)

1. Consultant must have an assignment on the project covering each entry date.
2. Entry dates must fall within the project's start and end dates.
3. Entry dates must fall within the timesheet's week.
4. Week must be the current or a past week (computed in `TIME_ZONE`).
5. Each entry: `0 < minutes ≤ 24h`.
6. Same consultant, same date, across all projects: total ≤ 24h.
7. Inactive project: no new assignments or timesheets; pending SUBMITTED timesheets can still be decided.
8. Only DRAFT or REJECTED timesheets are editable; APPROVED is locked forever.
9. Only the project's PM at decision time can approve or reject.
10. Rejection needs a reason; rejection is for the whole timesheet.
11. Role can change only while the user has no managed projects, assignments or timesheets.
12. A PM with active projects cannot be deactivated. Deactivating a consultant ends active assignments and deletes their API token.
13. Ending an assignment sets `end_date`; history stays visible.

### Duration input

One pure function `parse_duration(text) -> minutes` in the domain layer, wrapped by a Django form field and a DRF serializer field.

| Input | Minutes |
|---|---|
| `30m` | 30 |
| `2.5h` | 150 |
| `4h30m`, `4h 30m`, `4H30M` | 270 |
| `1d` | 480 (1 day = 8h) |
| `1d 2h` | 600 |
| `2.5` (bare number) | rejected |
| `abc`, empty | rejected |

Any whole minute is allowed. Display format: `4h 30m`.

---

## 5. Architecture

The as-built diagram and request flow are in [ARCHITECTURE.md](ARCHITECTURE.md).

```
Browser ──▶ Django template views ─┐
                                   ├──▶ services + selectors (visible_to) ──▶ models ──▶ PostgreSQL
API client / MCP ──▶ DRF api/v1 ───┘                 │
                                                      └──▶ AuditEvent + logging
```

| App | Contents |
|---|---|
| `accounts` | Custom User, user services, user-management views, token page, login |
| `projects` | Project, ProjectAssignment, services, selectors, views |
| `timesheets` | Timesheet, TimesheetEntry, duration parser, services, selectors, views |
| `audit` | AuditEvent, `record_event()` |
| `api` (`v1/`) | Serializers, views, permission classes, exception handler. No business rules. |
| `core` | Settings, request-ID middleware, logging config, shared exceptions |

Domain exceptions: `NotAllowed` → 403, `NotFound` → 404, `InvalidTransition` / `Conflict` → 409, `RuleViolation` → 400. Template views turn them into messages; a DRF exception handler turns them into the error body.

### Audit

- Written explicitly by services via `record_event(actor, event_type, entity, data, channel)`, inside the same transaction as the change.
- Events: `user.created`, `user.updated`, `user.deactivated`, `project.created`, `project.updated`, `assignment.added`, `assignment.ended`, `timesheet.created`, `timesheet.updated`, `timesheet.deleted` (DRAFT only), `timesheet.submitted`, `timesheet.approved`, `timesheet.rejected`, `api_token.regenerated`.
- `data` holds changed field names and values only; never passwords or tokens.
- Viewing: status history block on the timesheet detail page; full log in read-only Django admin (superusers only).

### Logging

- key=value lines, e.g. `event=timesheet.approved timesheet_id=12 actor_id=3 request_id=…`.
- Middleware sets a request ID and returns it in `X-Request-ID`; API error bodies include it.
- Never log passwords, tokens, note text or request bodies.

---

## 6. Template UI

| Role | Pages |
|---|---|
| Consultant | Dashboard (assigned projects, recent timesheets); weekly grid (Mon–Sun text inputs, duration strings, live total); timesheet detail with status history |
| PM | Pending-approvals queue across own projects (oldest first); project list; project detail (assignments, timesheets filterable by status and week); approve / reject (reason) |
| Admin | Users (create, edit, deactivate); projects (create, edit, deactivate, set PM); assignments |
| All | Login, logout, password change, API token page |

Bootstrap 5, server-rendered. Live total is a small vanilla JS script; the server re-validates everything.

---

## 7. REST API (`/api/v1/`)

Authentication: DRF `TokenAuthentication` plus `SessionAuthentication` (browsable API, CSRF applies). Tokens are issued on the self-service token page.

| Method and path | Caller | Purpose | Status codes | Tier |
|---|---|---|---|---|
| `GET /me/projects/` | Consultant | Assigned projects | 200, 401, 403 | 1 |
| `POST /timesheets/` | Consultant | Create with entries; `submit` flag (default `true`) | 201, 400, 401, 403, 409 | 1 |
| `GET /projects/{id}/timesheets/?status=&week_start=` | PM | Project timesheets, paginated | 200, 401, 403, 404 | 1 |
| `POST /timesheets/{id}/approve/` | PM | Approve | 200, 401, 403, 404, 409 | 1 |
| `POST /timesheets/{id}/reject/` | PM | Reject with `reason` | 200, 400, 401, 403, 404, 409 | 1 |
| `PUT /timesheets/{id}/` | Consultant | Replace entries of a DRAFT or REJECTED timesheet; `submit` flag | 200, 400, 401, 404, 409 | 2 |
| `GET /me/timesheets/?status=` | Consultant | Own timesheets | 200, 401, 403 | 2 |
| `GET /projects/?is_active=` | PM, Administrator | Visible projects, paginated; IDs for the project timesheets call | 200, 400, 401, 403 | 3 (for MCP) |
| `GET /me/pending-timesheets/` | PM | Submitted timesheets on own projects, oldest first, paginated | 200, 401, 403 | 3 (for MCP) |

### Request example

```json
POST /api/v1/timesheets/
{
  "project_id": 3,
  "week_start": "2026-11-23",
  "submit": true,
  "entries": [
    {"date": "2026-11-23", "duration": "8h", "note": "Workshop"},
    {"date": "2026-11-24", "duration": "4h30m"}
  ]
}
```

Responses return each entry with both `minutes` (integer) and `duration` (display string).

### Error body

```json
{
  "error": {
    "code": "duplicate_timesheet",
    "message": "A timesheet for this project and week already exists.",
    "fields": {},
    "details": {"existing_id": 41, "status": "REJECTED"},
    "request_id": "…"
  }
}
```

### Tier 2 API extras

- OpenAPI schema at `/api/v1/schema/` and Swagger UI at `/api/v1/docs/` via `drf-spectacular`. Built.
- `PageNumberPagination` (size 50, max 200). Built.
- `UserRateThrottle` (1000/hour). Not built; see the README's "Not built" list.

---

## 8. MCP adapter (Tier 3: built)

Local stdio server in `mcp_adapter/`, using the Python `mcp` SDK (2.3.0). Reads the user's API token from an environment variable and calls the REST API only. Role scope comes entirely from the API.

| Tool | API call |
|---|---|
| `list_my_projects` | `GET /me/projects/` |
| `list_my_timesheets` | `GET /me/timesheets/` |
| `draft_timesheet` | `POST /timesheets/` with `submit: false` |
| `submit_timesheet` | `POST /timesheets/` with `submit: true` for a new week; `PUT /timesheets/{id}/` with `submit: true` for an existing draft (a `POST` would get 409) |
| `update_timesheet` | `PUT /timesheets/{id}/` |
| `list_managed_projects` | `GET /projects/` |
| `list_pending_timesheets` | `GET /me/pending-timesheets/` |
| `list_project_timesheets` | `GET /projects/{id}/timesheets/` |
| `approve_timesheet` | `POST /timesheets/{id}/approve/` |
| `reject_timesheet` | `POST /timesheets/{id}/reject/` |

Guardrails: approve, reject and update carry `destructiveHint`; one `timesheet_id` per call (no bulk); reject requires a reason; entry notes and rejection reasons returned inside a labelled `untrusted_text` object (prompt-injection awareness); the MCP client's per-call approval prompt stays on; audit rows record channel `API`.

---

## 9. Testing

pytest-django, run against PostgreSQL in CI.

| # | Test |
|---|---|
| 1 | Consultant cannot submit for an unassigned project or a date outside the assignment |
| 2 | Cross-project daily total over 24h is rejected |
| 3 | API: PM B approving PM A's timesheet gets `404`; consultant approving own timesheet gets `403` |
| 4 | Approving a non-SUBMITTED timesheet gets `409`; rejecting without a reason gets `400`; successful transitions write audit rows |
| 5 | API `POST` for a duplicate week gets `409` with `existing_id`; `PUT` on a REJECTED timesheet resubmits it and writes an audit row |
| 6 | UI: consultant opening another consultant's timesheet gets `404` |
| 7 | `parse_duration` table-driven: valid inputs, bare number rejected, garbage rejected, over 24h rejected |

Concurrent double-approve is covered by design (`select_for_update`) and documented, not tested.

---

## 10. CI

GitHub Actions on pull requests to `main`, `dev` and `release/*`:

1. Check out the code.
2. Set up Python 3.12.
3. Start a PostgreSQL service container.
4. `pip install -r requirements-dev.txt`.
5. `ruff check .`
6. `pytest`.

---

## 11. Git workflow

Branches, commits and pull requests follow the **Development conventions** section of [AGENTS.md](../AGENTS.md). `dev` is cut from `main` after the first docs commit; one `feature/*` branch per vertical slice.

---

## 12. Build order and tiers

### Tier 1: must

1. Scaffold: settings from environment, custom User, Docker Compose for PostgreSQL, `.env.example`.
2. Models and migrations.
3. Duration parser and its tests.
4. Exceptions, `record_event`, selectors (`visible_to`), services.
5. Template UI: consultant weekly grid and detail; PM queue, project detail, decisions; admin projects and assignments.
6. `seed_demo` (reads `DEMO_PASSWORD`; 1 admin who is also superuser, 2 PMs, 4 consultants, 3 projects, timesheets in every state).
7. API: the four Tier 1 capabilities, permission classes, exception handler.
8. Tests 1–7 and the CI workflow.
9. README and one-page architecture diagram (Mermaid plus exported PNG).

### Tier 2: in order, as time allows

1. Custom user-management views (fallback: `create_user` management command that calls the service).
2. `PUT /timesheets/{id}/`.
3. `GET /me/timesheets/`.
4. API token self-service page (fallback: `drf_create_token` command).
5. Request-ID logging middleware.
6. Throttling and pagination (pagination built; throttling not built).
7. OpenAPI via `drf-spectacular`.

### Tier 3: document only

- MCP adapter (section 8). Built.
- Deactivation side effects (rule 12).
- Role-change rule (rule 11).

Any Tier 2 item not reached moves to the README's "Not built" list with its design.

---

## 13. Submission checklist mapping

| Brief checklist item | Covered by |
|---|---|
| Repository access granted | GitHub repository; invite reviewers |
| README instructions tested | Fresh-clone run-through before the final release |
| Application demonstrable with sample data | `seed_demo` |
| Tests run using the documented command | `pytest` documented in README |
| CI configuration included | `.github/workflows/ci.yml` |
| Architecture diagram distinguishes UI and API | Section 5, exported as PNG |
| Assumptions, limitations, production improvements | [ASSUMPTIONS.md](ASSUMPTIONS.md), summarised in README |
| No secrets committed | Environment variables, `.env.example`, `.gitignore` |
