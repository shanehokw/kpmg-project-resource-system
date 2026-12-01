# 0004. MCP adapter calls the REST API only

Status: accepted
Date: 2026-12-01

An optional Model Context Protocol (MCP) server lets AI assistants list projects and timesheets, submit timesheets, and approve or reject them. It could import the Django models directly or call the REST API.

The adapter is a separate local (stdio) process that authenticates with the user's API token and calls `/api/v1/` only. It has no database access and no business logic. Every rule, scope check and audit event therefore comes from the same path an external integration uses, and the adapter is a concrete proof that the API is a usable integration interface.

## Considered options

- **In-process MCP server importing models or services.** Rejected: it would be a third entry point to secure and keep in step, and it would couple the adapter to the Django deployment.
- **Remote (HTTP) MCP server inside the Django app.** Rejected for now: the MCP specification expects OAuth 2.1 for remote servers.

## Consequences

- Approve and reject tools take one timesheet per call, carry the `destructiveHint` annotation, and rely on the MCP client's per-call approval prompt. Audit events record channel `API`.
- Free text such as timesheet notes is returned as labelled data, because an assistant reading it is exposed to prompt injection.
