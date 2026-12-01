# 0003. DRF token authentication instead of JWT

Status: accepted
Date: 2026-12-01

The integration API needs authentication for external systems, automation tools and a planned local MCP adapter. The brief lists JWT as an optional enhancement.

The API uses Django REST Framework's built-in `TokenAuthentication`, plus `SessionAuthentication` for the browsable API. Each user generates or regenerates their own token on a self-service page, so integrations never hold a password. A static per-user key suits server-to-server callers and the MCP adapter, which reads one key from its environment; JWT's short-lived access tokens and refresh flow suit interactive mobile or browser clients, which are not the first consumers here.

## Considered options

- **`djangorestframework-simplejwt`.** Expiry and rotation are a stronger story for user-facing clients, but every machine client would need to store a password or keep refreshing tokens.
- **OAuth2 client credentials (`django-oauth-toolkit`).** The right answer for third-party system-to-system access; too heavy for this scope.

## Consequences

- DRF stores token keys unhashed, tokens never expire, and each user has one token. All three are documented limitations; `django-rest-knox` or OAuth2 are the production path.
- Deactivating a user deletes their token; DRF also rejects inactive users on every request.
