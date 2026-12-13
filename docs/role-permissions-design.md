# User Roles and Permissions Design

Status: design proposal for HELPDESK-31. This document does not implement RBAC.
Implementation of the role system belongs to HELPDESK-32 and HELPDESK-33.

## Current implementation findings

- `User.role` is an unconstrained `String(32)` with a database default of `employee`. Public registration omits the role and rejects extra fields, so registrants cannot choose it.
- Authentication uses a bearer JWT containing the user ID (`sub`); `get_current_user` resolves the current user from the database. There is no role-specific dependency.
- Tickets have a free-text `requester`, but no submitting-user or assigned-technician foreign key. Any authenticated user can list all tickets, read any ticket, and change any ticket's status. Ticket creation accepts a client-supplied requester and priority. The ticket statistics endpoint is public.
- Hardware asset reads are public. Asset create and update require any authenticated user; neither checks a role. `HardwareAsset` has no assignee relationship. The older `Asset` model has only a free-text `assigned_employee`.
- The frontend treats possession of a valid stored token as authenticated state. It has no role-aware authorization model. This is presentation only and must not be used as an access-control boundary.
- Existing tests verify the employee default and rejection of a client-supplied role, but do not cover role authorization or employee ticket ownership.
- Startup calls `Base.metadata.create_all`; it does not migrate existing tables. No migration tool or migration scripts were found.

## Recommended role model

Use one canonical role per account: `employee`, `technician`, or `administrator` (lowercase stored values). Represent it with a Python `UserRole` enum and a portable SQLAlchemy enum/check constraint, following the project's non-native enum convention. Keep the database default and public registration role as `employee`; do not accept role values from public registration.

Do not put the role in the JWT as an authorization source. Continue identifying the account by token subject and load the current role from the database on each protected request so a role change or account disable takes effect without waiting for token expiry. Add a reusable role dependency built on `get_current_user`. Missing/invalid credentials return 401; authenticated users lacking permission return 403. For employee-owned ticket details, return 404 for another user's ticket to avoid confirming its existence.

Enforce permissions and row scoping in backend routes and SQL queries. Frontend role-aware navigation is usability only. Keep role changes behind administrator-only backend operations, audit them, prevent technicians from changing roles, and protect the last active administrator from demotion or deactivation.

## Permission matrix

| Capability | Employee | Technician | Administrator |
| --- | --- | --- | --- |
| Register and log in | Yes; registration always creates an employee | No public role selection | No public role selection |
| Submit a support ticket | Yes; owner is set from the authenticated account | On-behalf creation requires a product decision | On-behalf creation requires a product decision |
| List and read tickets | Own tickets only | All tickets initially, including resolved and unowned legacy records | All tickets |
| Assign tickets | No | Assign to self or an eligible technician | All technician assignment permissions |
| Change ticket status or priority | No | Yes | Yes |
| View hardware inventory | Assigned equipment only | Full inventory | Full inventory |
| Create/edit hardware records | No | Yes | Yes |
| Assign/manage equipment | No | Yes | Yes |
| Manage user roles/users/system settings | No | No; cannot grant administrator role or promote self | Yes, subject to audit and last-admin safeguards |
| View administrative dashboard data | No; only explicitly scoped personal data | Operational support data | Yes |

### Endpoint authorization matrix (target)

| Endpoint or operation | Employee | Technician | Administrator |
| --- | --- | --- | --- |
| `POST /api/auth/register`, `POST /api/auth/login` | Public; registration creates employee only | Same | Same |
| `GET /api/auth/me` (new) | Own account and role | Own account and role | Own account and role |
| `GET /api/tickets`, `GET /api/tickets/{id}` | Query restricted to own submitted tickets | Existing role-scoped access | Existing role-scoped access |
| `GET /api/technician/tickets`, `GET /api/technician/tickets/{id}` | Forbidden | All tickets initially | All tickets |
| `POST /api/tickets` | Yes; server assigns ownership | On-behalf flow TBD | On-behalf flow TBD |
| Ticket assignment, status, and priority operations | Forbidden | Allowed with target/transition checks | Allowed |
| `GET /api/tickets/stats` | Personal-only counts if offered | Operational counts | Administrative counts |
| `GET /api/admin/dashboard/stats` | Forbidden | Forbidden | Aggregate ticket and hardware-asset counts |
| `GET /api/assets`, `GET /api/assets/{id}` | Assigned equipment only | Full inventory | Full inventory |
| `POST /api/assets`, `PATCH /api/assets/{id}` | Forbidden | Allowed | Allowed |
| Equipment assignment operations | Forbidden | Allowed | Allowed |
| User/role management operations (new) | Forbidden | Forbidden | Allowed with audit and safeguards |

For role-protected operations, unauthenticated callers receive 401 and authenticated callers without the required role receive 403. Ownership-scoped reads should return 404 when the record is not owned by that employee. The current public asset reads and public ticket statistics should be changed to match the target policy.

### HELPDESK-48 initial technician queue

The technician management list initially includes every ticket, irrespective of status or whether it has a verified submitter. Legacy unowned tickets remain visible to technicians and administrators, but not to employees. No assignment-based filtering is possible until HELPDESK-50 adds assignment data; status-based queue filtering is deferred to HELPDESK-51. The dedicated technician routes are `GET /api/technician/tickets` and `GET /api/technician/tickets/{ticket_id}`. Responses use `TicketRead`: `title` is the subject and `created_at` is the submission date.

## Required database changes

- Constrain `users.role` to the three canonical values. Add an account-active state (or integrate a trusted identity-provider state) so deactivated users and assignment targets can be rejected.
- Add `tickets.submitted_by_user_id` as the owner foreign key and `tickets.assigned_technician_id` as a nullable assignee foreign key. Keep requester text as a non-authoritative display value.
- Add a `hardware_asset_assignments` table linking hardware assets and users, with assignment/return timestamps and the assigning user.
- Add audit records for role changes and sensitive ticket/asset assignment changes, including actor and timestamp.

## Provisioning and security requirements

- **Initial administrator:** Provide a one-time operator-run bootstrap command, not a public registration option or hardcoded credential. Require an explicitly verified administrator identity, prompt for a password without echo (or use the approved identity provider), refuse to run if an administrator already exists, and record the bootstrap in an audit log. Store any operational secret in the deployment secret manager; never in source control or logs.
- **Registration and role changes:** Keep public registration employee-only. Only an authenticated administrator may change another account's role through a backend endpoint. Validate the target role against the canonical enum; audit actor, target, old/new role, time, and reason. Prevent self-promotion by employees/technicians and prevent removal of the last active administrator.
- **Backend authorization:** Apply the reusable role dependency to every protected endpoint, then apply data-level filters. Never rely on hidden frontend controls. Derive roles from the database, not client payloads or stale token claims.
- **Ticket ownership:** Add a submitting-user foreign key to tickets. New submissions set it from the authenticated user, not from `requester` text. Keep `requester` only as a display snapshot if needed. Technician assignment should reference a user and validate that the target is active and eligible.
- **Assigned equipment:** Add a user relationship for hardware assignments. Prefer an assignment/history table with asset, employee, assigning actor, start, and return timestamps so reassignment and audit history are preserved. Do not treat free-text `assigned_employee` as an authorization key.
- **Audit and lifecycle:** Record role changes, ticket assignment/priority/status changes, and equipment assignment changes. Prefer deactivation over hard deletion so ownership and audit references remain valid.

## Database migration and legacy data

Use a versioned database migration before deploying model changes; `create_all()` will not alter existing tables. Preflight all distinct existing role values. Normalize only explicitly approved exact values. If an unknown value is found, stop the migration for review rather than silently granting privileges or guessing a role. Map confirmed employees to `employee`; grant technician/administrator only from an approved roster. Add the role constraint only after the data is validated.

Add `submitted_by_user_id` as nullable in a staged migration, populate it only where a trustworthy account identifier exists (for example, an audited submission identity or a verified, unique email mapping), and make new writes set it immediately. `requester` is currently arbitrary text and may be a name, shared mailbox, or another person's name; do not fuzzy-match names or assume it equals the logged-in user. Leave ambiguous/unmatched legacy tickets unowned, keep them out of employee queries, and provide a restricted administrator/technician review process. Make the column non-null only if every historical row is resolved or the product explicitly chooses an archived/unowned-ticket policy. Preserve the original requester text for display and audit.

For legacy remediation, first produce a review-only report that links each candidate ticket to independent, verifiable evidence of the submitting account, such as a trusted historical user ID or an audited submission identity. An authorized reviewer must approve each proposed link before a separately audited correction records the ticket, user, evidence source, reviewer, and time. Requester text alone is never sufficient evidence. Tickets without unambiguous evidence remain unowned and inaccessible to employees; do not bulk-match or rewrite them automatically.

## Required implementation areas

- **Backend:** `app/enums.py` and `app/models.py` for canonical role and ownership/assignment relationships; `app/schemas.py` for safe request/response fields; `app/auth.py` for role dependencies and current-user data; `app/tickets.py` and `app/assets.py` for role checks and scoped queries; an administrator-only user/role router; versioned migrations and audit records.
- **Frontend:** `src/api.js` for current-user/role and role-protected APIs; `src/App.jsx` and `src/ProfileMenu.jsx` for role-aware navigation; ticket and asset pages for appropriately scoped UI. Backend remains authoritative.
- **Tests:** Add role fixtures and positive/negative authorization tests in `backend/tests/test_auth.py` and `backend/tests/test_api.py`; cover ownership isolation, unknown/disabled users, role changes, assignment eligibility, and last-administrator protection. Add frontend tests for role-specific presentation without treating them as security tests.

## Decisions required before implementation

1. Decide whether the all-ticket initial queue should later be narrowed by assignment (HELPDESK-50) and/or status (HELPDESK-51).
2. Decide whether administrators may be ticket assignees and which roles may assign/reassign other technicians.
3. Decide whether technicians/admins may submit tickets on behalf of employees and how the true submitting account is recorded.
4. Define status transitions, reopening/cancellation rights, and whether any status is administrator-only. The current model has only Open, In Progress, and Resolved.
5. Decide whether employee ticket statistics are needed and which operational metrics technicians may see.
6. Confirm whether public asset reads should be removed immediately in favor of authenticated, assigned-equipment-only employee access.
7. Define hardware assignment history/return behavior and whether an administrator may act as an equipment assignee.
8. Define role-change approval, audit retention, user deactivation, last-admin recovery, and the trusted source for the initial administrator.
9. Define how ambiguous legacy tickets are reviewed and whether unresolved records remain restricted indefinitely or are archived.

## HELPDESK-13 confirmed equipment assignment policy

The following decisions were confirmed for the equipment assignment implementation:

- Only active users with the `employee` role may receive hardware. Technicians and administrators may act as assigning or returning actors, but cannot be recipients.
- Employees may read only their current assignments through an authenticated, self-scoped endpoint. They cannot select another user ID or view assignment history. Assignment history is restricted to technicians and administrators.
- Store each assignment as a separate history row with the asset, employee, assigning actor, assignment timestamp, and nullable return actor/timestamp. Reassignment closes the prior row and creates the replacement in one transaction. A partial unique index permits at most one active assignment per asset.
- Assignment and return operations own the `Available`/`Assigned` transitions. Ordinary asset creation and patching cannot set `Assigned`. Retirement is allowed only when no active assignment exists.
- Preserve existing `HardwareAsset` rows and statuses. Do not infer assignment owners or backfill history from the separate legacy `Asset.assigned_employee` field. An existing `HardwareAsset` marked `Assigned` without a verified active assignment remains unchanged and requires manual staff reconciliation.
- The assignment schema and migration must accommodate startup's `Base.metadata.create_all()` before Alembic: fresh schemas may already contain the new model-created table when revision `20261212_03` runs.
