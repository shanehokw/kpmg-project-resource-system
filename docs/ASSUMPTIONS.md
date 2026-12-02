# Assumptions, Limitations and Production Improvements

Companion to [PLAN.md](PLAN.md). The README summarises this file.

## Business assumptions

| # | Assumption | Reason |
|---|---|---|
| A1 | Each user has exactly one role: Administrator, Project Manager or Consultant. | Keeps authorization simple. A PM who also logs hours is out of scope. |
| A2 | Administrators manage people and projects but do not approve timesheets. | Approval accountability stays with the project's PM. |
| A3 | Each project has exactly one PM. | One approver per timesheet. |
| A4 | One timesheet covers one consultant, one project and one ISO week (Monday start), with one entry per day. | Gives every timesheet a single approver. Enterprise tools often use one weekly timesheet across all projects with per-line approval routing; that is a deliberate simplification here. |
| A5 | 1 day = 8 hours for duration input (`1d`). | Common consulting convention. |
| A6 | Durations are stored as whole minutes; any whole minute is allowed. | No rounding errors; no billing increment imposed. |
| A7 | Duration input must carry a unit (`d`, `h`, `m`). Bare numbers are rejected. | Avoids ambiguity between hours and days. |
| A8 | A consultant cannot log more than 24 hours on one date across all projects. | Basic data-quality rule. |
| A9 | Timesheets can be submitted for the current or past weeks only. There is no backdating limit. | Blocks obviously wrong future entries. Period close is out of scope. |
| A10 | Entry dates must fall within both the assignment period and the project dates. | An assignment defines when a consultant may bill to a project. |
| A11 | Rejection applies to the whole timesheet and requires a reason. | Per-entry rejection would double the state model. |
| A12 | An approved timesheet is locked permanently. There is no reopen. | Approved hours feed billing and payroll. |
| A13 | When a project's PM changes, the current PM decides pending timesheets. | Authorization checks the manager at the moment of the decision, matching normal team handover. |
| A14 | Ending an assignment sets its end date. Existing timesheets stay visible, and pending ones can still be decided. | History survives. |
| A15 | An inactive project accepts no new assignments or timesheets, but pending timesheets can still be decided. | Lets a project wind down cleanly. |
| A16 | Users, projects and assignments are never hard-deleted; they are deactivated. Only a consultant's own DRAFT timesheet can be deleted. | Timesheets are financial records. |
| A17 | A user's role can change only while they have no managed projects, assignments or timesheets. | Prevents orphaned or inconsistent data. |
| A18 | Week boundaries and "today" are computed in one configurable `TIME_ZONE` (default UTC). | Per-user time zones are out of scope. |
| A19 | The Administrator role is separate from Django's superuser flag. Django admin is read-only and for operations staff only. | All writes go through the services, so the audit trail and business rules cannot be bypassed. |
| A20 | A project's code cannot change after creation. | Codes identify projects to people and to integrations. |
| A21 | Submitting checks every rule again, and resubmitting clears the previous rejection reason and decision from the timesheet. | An assignment may end or a project may be deactivated after a draft is saved. Earlier decisions stay in the audit log. |
| A22 | A Consultant keeps seeing a project after their assignment ends; the list of assigned projects only shows current and upcoming assignments. | History stays visible (A14) without cluttering day-to-day lists. |
| A23 | In the weekly grid a blank day has no entry, and a note needs a duration on the same day. Opening the grid for a project and week that already has a timesheet goes to that timesheet instead. | One timesheet per project and week (A4); a note on its own records no time. |
| A24 | Every page needs a signed-in user, except the login page. Password reset by email is not offered; an Administrator or superuser sets passwords. | The system sends no email (L10). |
| A25 | The first Administrator is created on the command line, with no acting user recorded in the audit event (`createsuperuser`, or `seed_demo` through the user service). Every later user is created by an Administrator. | Someone has to exist before anyone can sign in. |
| A26 | Administrators can list any project's timesheets over the API, read-only; only the project's Project Manager approves or rejects. | Reporting and payroll integrations need every project; decisions stay with the PM (business rule 9). |
| A27 | In the API, a `project_id` the caller cannot see is reported as an invalid field (400), and the `week_start` filter accepts any date in the week. | Hides whether a project exists, as 404 does elsewhere (ADR 0006); saves clients working out Mondays. |

## Known limitations

| # | Limitation |
|---|---|
| L1 | One weekly timesheet per project, not one across all projects. |
| L2 | No forced password change on first login and no invite-by-email flow. The admin sets the initial password. |
| L3 | DRF tokens are stored unhashed, never expire, and are limited to one per user. |
| L4 | Login, logout and failed-login events are not written to the audit table. |
| L5 | Editing and resubmitting a timesheet over the API needs the timesheet ID, which the client gets from the `409` response or a listing. There is no "sync this week" upsert. |
| L6 | Concurrent double-approve is prevented by row locking, but has no automated test. |
| L7 | Throttle counters use the local-memory cache, so they are not shared across processes. |
| L8 | No per-user time zones. |
| L9 | No timesheet period close or backdating limit. |
| L10 | No notifications. |
| L11 | Anything left in Tier 2 or Tier 3 of the plan. The README lists these with their designs. |
| L12 | Audit events are append-only in application code (`save()` and `delete()` on an existing event raise). Bulk queryset `update()` / `delete()` or raw SQL could still change them. |
| L13 | One assignment row per consultant and project. A consultant whose assignment ended cannot be assigned to the same project again; the request returns a conflict. |
| L14 | Changing a project's dates does not re-check timesheets that already have entries outside the new dates. |
| L15 | The grid's live total is calculated in the browser and shows invalid values as they are typed; the server parses and checks every value again on save. A browser with JavaScript off still works, without the live total. |
| L16 | Recording time starts from the consultant's current and upcoming assignments (A22). A timesheet for a past week on an assignment that has since ended cannot be started from the UI. |
| L17 | `createsuperuser` is Django's own command and bypasses the user service, so it records no audit event. `seed_demo` creates its Administrator through the service. |
| L18 | Until the token page (Tier 2) exists, tokens are created with `manage.py drf_create_token`, which records no audit event. |

## Production improvements

| Area | Improvement |
|---|---|
| API authentication | OAuth2 client credentials (`django-oauth-toolkit`) for system-to-system integrations; hashed, expiring, multiple tokens per user (`django-rest-knox`); scoped tokens such as read-only or no approval rights. |
| API safety | `Idempotency-Key` header on `POST`; a server-side switch that disables approve and reject for API tokens. |
| API scale | Redis-backed throttling and caching; cursor pagination for large lists. |
| API versioning | Keep `/api/v1/` stable; publish `/api/v2/` alongside it for breaking changes, with a deprecation window; OpenAPI schema diff checked in CI. |
| MCP | For a remote (HTTP) MCP server, OAuth 2.1 as the MCP specification requires; scoped tokens per agent. |
| Accounts | Forced password change, invite-by-email, single sign-on (SSO), multi-factor authentication (MFA). |
| Audit | Login, logout and failed-login events; export to a write-once store; revoke `UPDATE` and `DELETE` on the audit table from the application's database role. |
| Timesheets | One weekly timesheet across all projects with per-line approval routing; period close; reopen by admin with audit; delegated approvers. Move the transition table to a state-machine library (for example viewflow's FSM) once states and side effects grow. |
| Project lifecycle | Replace `is_active` with PROPOSED → ACTIVE → ON_HOLD → CLOSED, with rules such as no timesheets while on hold and close only when nothing is pending. |
| User lifecycle | Replace `is_active` with INVITED → ACTIVE → SUSPENDED → OFFBOARDED, tied to invite-by-email and single sign-on (SSO) provisioning. |
| Observability | JSON logs shipped to a central store; metrics and error tracking (for example Sentry); health-check endpoint. |
| Notifications | Email or chat notification on submit, approve and reject, delivered asynchronously (for example Celery). |
| Deployment | Docker image, managed PostgreSQL, a CD pipeline with staging, secrets from a secret manager. |
