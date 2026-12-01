# 0008. Application role separate from Django admin flags; Django admin read-only

Status: accepted
Date: 2026-12-01

Django ships an admin site controlled by `is_staff` and `is_superuser`. A reader would expect it to be the Administrator's UI. But Django admin writes straight to the models, which would bypass the service rules and the audit trail (ADR 0005).

The application role (`ADMIN`, `PM`, `CONSULTANT`) is a field on the custom user model and is the only thing the custom UI and the API check. Administrators do all their work in custom views that call services. Django admin is mounted for superusers only, as an operations tool, and every model is registered read-only (no add, change or delete). It doubles as the browser for the audit log.

## Considered options

- **Django admin as the Administrator UI.** Rejected: it bypasses services and audit.
- **Role implies `is_staff`.** Rejected: mixes the two permission systems and gives business administrators a generic data editor.
- **No Django admin, custom audit page.** Rejected for scope: Django admin's list filters and search give a usable audit browser for a few lines of code.
