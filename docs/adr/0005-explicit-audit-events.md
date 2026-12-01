# 0005. Generic append-only audit table written explicitly by services

Status: accepted
Date: 2026-12-01

The system must record who created users and projects, who assigned consultants, and who submitted, approved or rejected each timesheet, from either interface.

One `AuditEvent` table records every business event: actor, event type (`entity.past_tense_verb`), entity type (enum) and entity ID (string), a JSON `data` field of changed values, the channel (enum: `UI`, `API`, `CLI`) and a timestamp. Rows are only ever inserted. Services call `record_event(...)` explicitly inside the same database transaction as the change, so a change and its audit event are committed or rolled back together.

## Considered options

- **Django signals (`post_save`).** Rejected: signals do not know the actor or the channel, and they fire on seed data and migrations.
- **A status-history table per entity.** Rejected: one table per entity, and user and project events would need their own.
- **`GenericForeignKey` instead of an entity-type enum and string ID.** Rejected: the enum and ID stay readable after the target row is deactivated, and are simpler to query and index.

## Consequences

- Any write that bypasses the services also bypasses the audit trail; this is why Django admin is read-only (ADR 0008).
- `data` never contains passwords or tokens. Logins and failed logins are not audited here; they are a production improvement.
