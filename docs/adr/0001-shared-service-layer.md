# 0001. Template UI and API share one service and selector layer

Status: accepted
Date: 2026-12-01

The application has two entry points that perform the same business operations: server-rendered Django views for people and a Django REST Framework API for integrations. If each entry point enforced its own rules, the two would drift and an integration could do something the UI forbids.

All writes and business rules live in each app's `services.py`; reads that both interfaces need live in `selectors.py`, and record-level scoping lives in one queryset method, `visible_to(user)`. Template views and API views only translate input, call a service or selector, and render the result. Services check the actor's rights themselves, so a caller that skips the view-level role gate (a management command, the API, a future client) is still held to the same rules.

## Considered options

- **Rules in models (`save()`, `clean()`).** Rejected: model methods have no actor, so "only the project's PM may approve" cannot live there, and `save()` side effects fire on seed data and migrations.
- **Rules in forms and serializers.** Rejected: that is exactly the duplication this decision avoids.
- **UI consumes the REST API.** Rejected: doubles the work for a server-rendered UI and still needs a home for the rules behind the API.

## Consequences

- Services raise domain exceptions (`NotAllowed`, `InvalidTransition`, `RuleViolation`), never HTTP responses. Template views map them to messages; a DRF exception handler maps them to status codes.
- Business-rule tests target services directly; interface tests only check wiring and status codes.
