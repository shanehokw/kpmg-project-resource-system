# Entity Relationship Diagram

The data model as implemented in the Django models. Terms follow [CONTEXT.md](../CONTEXT.md); the reasoning behind the shape is in [ADR 0002](adr/0002-timesheet-per-project-week.md) (one timesheet per consultant, project and week), [ADR 0005](adr/0005-explicit-audit-events.md) (audit table) and [ADR 0007](adr/0007-durations-as-integer-minutes.md) (minutes).

```mermaid
erDiagram
    USER ||--o{ PROJECT : "manages"
    USER ||--o{ PROJECT_ASSIGNMENT : "is assigned"
    USER ||--o{ PROJECT_ASSIGNMENT : "assigned by"
    PROJECT ||--o{ PROJECT_ASSIGNMENT : "staffed by"
    USER ||--o{ TIMESHEET : "records"
    PROJECT ||--o{ TIMESHEET : "billed to"
    USER |o--o{ TIMESHEET : "decides"
    TIMESHEET ||--o{ TIMESHEET_ENTRY : "contains"
    USER |o--o{ AUDIT_EVENT : "acts in"

    USER {
        bigint id PK
        varchar username UK
        varchar email
        varchar first_name
        varchar last_name
        varchar role "enum: ADMIN, PM, CONSULTANT"
        boolean is_active
        boolean is_superuser "read-only Django admin only"
        datetime date_joined
    }

    PROJECT {
        bigint id PK
        varchar code UK
        varchar name
        varchar client
        bigint manager_id FK "User with role PM"
        date start_date
        date end_date "null = open-ended"
        boolean is_active
        datetime created_at
        datetime updated_at
    }

    PROJECT_ASSIGNMENT {
        bigint id PK
        bigint project_id FK "UK with consultant_id"
        bigint consultant_id FK "User with role CONSULTANT"
        date start_date
        date end_date "null = ongoing"
        bigint assigned_by_id FK
        datetime created_at
    }

    TIMESHEET {
        bigint id PK
        bigint consultant_id FK "UK with project_id, week_start"
        bigint project_id FK
        date week_start "a Monday"
        varchar status "enum: DRAFT, SUBMITTED, APPROVED, REJECTED"
        datetime submitted_at
        bigint decided_by_id FK "null until approved or rejected"
        datetime decided_at
        text rejection_reason
        datetime created_at
        datetime updated_at
    }

    TIMESHEET_ENTRY {
        bigint id PK
        bigint timesheet_id FK "UK with date"
        date date
        int duration_minutes "1 to 1440"
        varchar note
    }

    AUDIT_EVENT {
        bigint id PK
        bigint actor_id FK "null for system tasks"
        varchar event_type "enum, e.g. timesheet.approved"
        varchar entity_type "enum: USER, PROJECT, ASSIGNMENT, TIMESHEET"
        varchar entity_id "no FK; survives deactivation"
        jsonb data "changed values only"
        varchar channel "enum: UI, API, CLI"
        datetime created_at
    }
```

## Tables

| Entity | Django model | Table |
|---|---|---|
| USER | `accounts.User` | `accounts_user` |
| PROJECT | `projects.Project` | `projects_project` |
| PROJECT_ASSIGNMENT | `projects.ProjectAssignment` | `projects_projectassignment` |
| TIMESHEET | `timesheets.Timesheet` | `timesheets_timesheet` |
| TIMESHEET_ENTRY | `timesheets.TimesheetEntry` | `timesheets_timesheetentry` |
| AUDIT_EVENT | `audit.AuditEvent` | `audit_auditevent` |

## Database constraints

Only uniqueness is enforced by the database; every other rule lives in the services (README, Database columns).

| Constraint | Columns |
|---|---|
| `unique_project_code` | `Project.code` |
| `unique_assignment_per_project_consultant` | `ProjectAssignment.project`, `consultant` |
| `unique_timesheet_per_consultant_project_week` | `Timesheet.consultant`, `project`, `week_start` |
| `unique_entry_per_timesheet_date` | `TimesheetEntry.timesheet`, `date` |

## Delete behaviour

| Foreign key | `on_delete` | Why |
|---|---|---|
| `TimesheetEntry.timesheet` | `CASCADE` | Deleting a DRAFT timesheet, the one delete the system allows, removes its entries |
| Every other foreign key | `PROTECT` | Users, projects and timesheets are deactivated, never deleted |

## Indexes

| Index | Columns | Serves |
|---|---|---|
| `timesheet_project_status_idx` | `Timesheet.project`, `status` | PM approvals queue |
| `audit_entity_idx` | `AuditEvent.entity_type`, `entity_id` | History of one record |
| `audit_created_at_idx` | `AuditEvent.created_at` | Audit log by date |

Foreign keys and unique constraints are indexed automatically by PostgreSQL and Django.

## Rules not visible in the diagram

| Rule | Enforced in |
|---|---|
| `Project.manager` has role PM; `ProjectAssignment.consultant` has role CONSULTANT | Project services |
| Entry dates fall within the timesheet's week, the assignment and the project dates | Timesheet services |
| A consultant's minutes for one date across all projects total at most 1440 | Timesheet services |
| Status moves follow the allowed transitions table | Timesheet services |
| Audit events are never changed or deleted | `AuditEvent.save()` and `delete()` |
