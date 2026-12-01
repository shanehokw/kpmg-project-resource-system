# 0002. One timesheet per consultant, project and week

Status: accepted
Date: 2026-12-01

Enterprise timesheet tools usually give a consultant one weekly timesheet covering every project, and route each project's lines to that project's manager for approval. That means partial approval, per-line status and a timesheet that is "approved" only when every line is.

A timesheet here covers exactly one consultant, one project and one ISO week (Monday start), with one entry per day. Each timesheet therefore has exactly one approver, the project's PM, and one status. The rule "no more than 24 hours per day across all projects" is enforced in the submit service by summing the consultant's other timesheets for the same dates.

## Considered options

- **One timesheet per consultant per week, per-line approval.** Closer to industry practice; rejected for this scope because it multiplies the status model and the approval UI.
- **One row per consultant, project and day, no weekly header.** Rejected: approving day by day is not how approval works, and there is nothing to attach a weekly status to.

## Consequences

- A consultant on three projects submits three timesheets a week. Moving to a cross-project timesheet later is a data migration (group existing timesheets by consultant and week) plus a per-line status; it is listed under production improvements.
