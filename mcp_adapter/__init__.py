"""MCP adapter: a local stdio server over the integration API (ADR 0004).

It authenticates with one user's API token and calls `/api/v1/` only. It has
no database access and no business rules, so role scope, validation and
audit events all come from the API.
"""
