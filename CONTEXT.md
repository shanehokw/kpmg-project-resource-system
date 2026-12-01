# Project Resource & Timesheets

How a consulting firm staffs consultants onto client projects and records and approves the hours they work.

## People

**Administrator**:
A person who manages people, projects and assignments for the firm.
_Avoid_: Admin user, superuser, staff

**Project Manager (PM)**:
The one person accountable for a project, who staffs it and decides its timesheets.
_Avoid_: Approver, lead, owner

**Consultant**:
A person who works on client projects and records their hours.
_Avoid_: Employee, resource, worker, member

**Role**:
Which of Administrator, Project Manager or Consultant a person is. Each person has exactly one.
_Avoid_: Group, permission, user type

## Staffing

**Project**:
A piece of client work with a code, a client, a date range and one Project Manager.
_Avoid_: Engagement, job

**Assignment**:
A Consultant's placement on a Project for a date range, which permits them to record hours on it.
_Avoid_: Allocation, membership, booking

## Time

**Week**:
Seven days starting on Monday, identified by the Monday's date.
_Avoid_: Period, pay period

**Timesheet**:
One Consultant's hours on one Project for one Week.
_Avoid_: Time card, time report

**Entry**:
The hours recorded on a Timesheet for one day, with an optional note.
_Avoid_: Line, log, time record

**Duration**:
An amount of time written with units, such as `1d`, `4h30m` or `30m`, where one day is eight hours.
_Avoid_: Hours (when the unit is unclear)

## Approval

**Status**:
Where a Timesheet is in approval: Draft, Submitted, Approved or Rejected.
_Avoid_: State, stage

**Submit**:
A Consultant handing a Timesheet to the Project Manager for a Decision.
_Avoid_: Send, file

**Decision**:
A Project Manager approving or rejecting a Submitted Timesheet. A rejection always carries a reason.
_Avoid_: Review, sign-off

**Channel**:
Where an action came from: the web UI, the integration API, or a command-line task.
_Avoid_: Source, origin

**Audit event**:
A permanent record of who did what to which record, when, and through which Channel.
_Avoid_: Log entry, history item
