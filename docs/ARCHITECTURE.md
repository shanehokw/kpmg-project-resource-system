# Architecture

One Django project with two entry points, the server-rendered **Template UI** for people and the **Integration API** at `/api/v1/` for systems. Both call the same service layer, so business rules, record scoping and audit events are identical whichever way a request arrives. The PNG is exported from [architecture/architecture.mmd](architecture/architecture.mmd).

![Architecture diagram](architecture/architecture.png)

## Layers

| Layer | Where | Does | Never does |
|---|---|---|---|
| Middleware | `config/settings.py` `MIDDLEWARE` | Request ID and log line, session, authentication, sign-in required for pages, CSRF, `NotFound` / `NotAllowed` to 404 / 403 for pages | Business rules |
| Template UI | `<app>/views.py`, `forms.py`, `templates/` | Parse form input, call a service or selector, render HTML, show rule errors on the form | Write to the database directly |
| Integration API | `api/` | Token or session authentication, role permission classes, serializers, pagination, one error body, OpenAPI schema and Swagger UI | Business rules; it has no models |
| Services | `<app>/services.py` | Every write and business rule in one `transaction.atomic` block, with `record_event()` inside it | Render or parse HTTP |
| Selectors | `<app>/selectors.py` | Shared reads, scoped by `visible_to(user)` so unseen records read as missing (ADR 0006) | Write |
| Models | `<app>/models.py` | Fields, constraints, query sets | Cross-record rules |
| MCP adapter | `mcp_adapter/` | A separate stdio process for AI assistants. Each tool makes one API call with one user's token (ADR 0004) | Database access or business rules; it imports nothing from Django |
| Django admin | `/django-admin/` | Read-only view of every table, including the audit log, for superusers (ADR 0008) | Any write |

## A request through each entry point

| Step | Template UI: PM approves | Integration API: PM approves |
|---|---|---|
| 1 | `POST /timesheets/12/approve/` with a session cookie and CSRF token | `POST /api/v1/timesheets/12/approve/` with `Authorization: Token …` |
| 2 | `RequestIdMiddleware` sets the request ID | Same |
| 3 | View checks the role, calls `approve_timesheet(actor, timesheet, channel=UI)` | `IsProjectManager` checks the role, view calls `approve_timesheet(…, channel=API)` |
| 4 | Service locks the row, checks the state and that the PM manages the project, saves, records `timesheet.approved` | Same service, same checks |
| 5 | Redirect with a message; a rule error is shown on the page | `200` with the timesheet; a rule error becomes the standard error body with `request_id` |
| 6 | After commit: one audit log line and one request log line | Same |

## Errors

| Domain exception | Page | API |
|---|---|---|
| `RuleViolation` | Message on the form | `400` |
| `NotAllowed` | `403` page | `403` |
| `NotFound` | `404` page | `404` |
| `Conflict`, `InvalidTransition` | Message on the page | `409` |

## Decisions

The reasoning behind this shape is in the ADRs: [0001](adr/0001-shared-service-layer.md) shared service layer, [0003](adr/0003-drf-token-authentication.md) token authentication, [0004](adr/0004-mcp-adapter-over-rest-api.md) MCP adapter over the REST API, [0005](adr/0005-explicit-audit-events.md) explicit audit events, [0006](adr/0006-404-for-unseen-records.md) 404 for unseen records, [0008](adr/0008-role-separate-from-django-admin.md) role separate from Django admin.

## Diagram source

```mermaid
flowchart TB
    subgraph clients["Clients"]
        browser["Browser<br/>Admin, PM, Consultant"]
        integ["API client<br/>Postman, scripts"]
        mcp["MCP adapter (stdio)<br/>AI assistant, one user's token"]
        ops["Superuser<br/>operations"]
    end

    subgraph django["Django 5.2 application"]
        mw["Middleware<br/>RequestId, Session, Auth,<br/>LoginRequired, CSRF, DomainError"]

        subgraph ui["Template UI"]
            views["Server-rendered pages<br/>Views, forms, Bootstrap<br/>channel = UI"]
        end

        subgraph api["Integration API"]
            apiviews["DRF at /api/v1/<br/>Token or session auth<br/>Permission classes<br/>Serializers, pagination<br/>Exception handler, channel = API"]
        end

        admin["Django admin<br/>read-only (ADR 0008)"]

        subgraph core["Service layer"]
            services["services.py (ADR 0001)<br/>every write and business rule<br/>@transaction.atomic"]
            selectors["selectors.py<br/>reads scoped by visible_to(user)"]
            audit["record_event()<br/>same transaction (ADR 0005)"]
        end

        models["Models<br/>User, Project, ProjectAssignment,<br/>Timesheet, TimesheetEntry, AuditEvent"]
    end

    db[("PostgreSQL 17")]
    logs[["stdout<br/>key=value logs with request_id"]]

    browser -->|"HTML forms, session cookie"| mw
    integ -->|"JSON, Authorization: Token"| mw
    mcp -->|"same API calls"| mw
    ops -->|"/django-admin/"| mw
    mw --> views
    mw --> apiviews
    mw --> admin
    views --> services
    views --> selectors
    apiviews --> services
    apiviews --> selectors
    services --> audit
    services --> models
    selectors --> models
    audit --> models
    admin -->|"read only"| models
    models --> db
    audit -. "after commit" .-> logs
    mw -. "one line per request" .-> logs

    classDef uiStyle fill:#e8f1fb,stroke:#2b6cb0,color:#1a365d
    classDef apiStyle fill:#fdf0e6,stroke:#c05621,color:#652b19
    classDef coreStyle fill:#eaf6ee,stroke:#2f855a,color:#1c4532
    class browser,views uiStyle
    class integ,mcp,apiviews apiStyle
    class services,selectors,audit coreStyle
```

To regenerate the PNG, paste the source into any Mermaid renderer (for example mermaid.live) and export it.
