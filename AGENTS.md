# AGENTS.md

Instructions for AI coding assistants working in this repository.

## Before changing code

- Use the domain terms in [CONTEXT.md](CONTEXT.md) for names in code, docs and commit messages.
- Check [docs/PLAN.md](docs/PLAN.md) for scope, business rules and build order. Work outside the plan needs the developer's agreement first.
- Read the relevant ADR in [docs/adr/](docs/adr/) before changing architecture, authentication, auditing, status codes or duration handling.

## Where code goes

- Every business rule and every write lives in the app's `services.py`; shared reads live in `selectors.py`; record scoping uses `visible_to(user)` (ADR 0001).
- Template views, forms, serializers and API views stay thin: parse input, call a service or selector, render the result.
- Every service that changes data calls `record_event(...)` in the same transaction (ADR 0005).
- Changes to data go through services, which also covers management commands and seed data.

## Conventions

Branches, commits, pull requests, code style, layout, naming and tests follow the **Development conventions** section of [README.md](README.md).

- Branch from `dev` as `feature/<slug>` (or `fix/`, `docs/`, `chore/`). The developer merges pull requests.
- Create migration files with `makemigrations`; the developer applies them.
- Keep secrets in environment variables; add new ones to `.env.example` with a placeholder value.

## Keeping docs current

- New assumption or limitation: add it to [docs/ASSUMPTIONS.md](docs/ASSUMPTIONS.md).
- New domain term: add it to [CONTEXT.md](CONTEXT.md).
- Decision that is hard to reverse, surprising and a real trade-off: propose an ADR using the process in the README.
