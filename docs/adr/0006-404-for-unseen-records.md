# 0006. 404 for records outside the user's scope, 403 for forbidden actions

Status: accepted
Date: 2026-12-01

When a user asks for a record they should not see, returning 403 confirms that the record exists. For timesheets and projects, that leaks information about other consultants and other PMs' work.

Every lookup goes through `visible_to(user)`. A record outside that scope returns 404, in both the UI and the API. A record the user can see, but an action their role cannot take on it, returns 403: for example, a consultant calling approve on their own timesheet. Wrong status for the action, or a duplicate week, returns 409; invalid input returns 400.

## Consequences

- Tests assert 404 for cross-scope access, not 403. A reader expecting 403 everywhere should read this ADR before "fixing" it.
