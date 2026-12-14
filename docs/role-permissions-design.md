# User Roles and Permissions Design

Status: historical design proposal for HELPDESK-31, with implementation status updated. The original rationale is retained; completed work and remaining work are identified below.

## Current implementation findings

- `User.role` uses the canonical `employee`, `technician`, and `administrator` values, with database validation and employee-only public registration. Active-account state is checked during authentication.
- Authenticated requests resolve the current user and role from the database. Role dependencies enforce restricted operations; missing/invalid credentials receive 401 and authenticated users without permission receive 403.
- Tickets have a nullable `submitted_by_user_id` owner foreign key. Employees can list and read only their own submitted tickets through `GET /api/tickets` and `GET /api/tickets/{ticket_id}`; other users' individual tickets return 404. Technicians and administrators can list/read all tickets and update statuses. Ticket statistics are staff-only.
- Legacy tickets with no verified submitter remain unowned and are deliberately excluded from employee ticket results; they remain available to staff.
- Hardware asset reads and changes are role-scoped. Employees can view only their current assignments; technicians and administrators retain full inventory and assignment-management access.
- The frontend provides role-aware navigation and route presentation, but backend authorization remains the security boundary.
- Backend tests cover ticket ownership and role restrictions, including exclusion of unowned legacy tickets. Startup migrations are maintained separately from SQLAlchemy model initialization.

## Original role design (implemented)

The design selected one canonical role per account: `employee`, `technician`, or `administrator` (lowercase stored values). This is implemented with the `UserRole` enum, a database check constraint, and an `employee` default. Public registration creates employees and rejects client-supplied roles.

The bearer token identifies the account by subject; authentication reloads the active user and role from the database. Reusable role dependencies enforce authorization: missing or invalid credentials return 401 and authenticated users without permission return 403. Employee ticket detail requests for another user's ticket return 404.

Backend routes enforce role permissions and row scoping; frontend role-aware navigation is presentation only. Administrator-only role management, role-change auditing, and protection against demoting the last active administrator are implemented.

## Permission matrix

| Capability | Employee | Technician | Administrator |
| --- | --- | --- | --- |
| Register and log in | Yes; registration always creates an employee | No public role selection | No public role selection |
| Submit a support ticket | Yes; owner is set from the authenticated account | On-behalf creation requires a product decision | On-behalf creation requires a product decision |
| List and read tickets | Own tickets only | All tickets initially, including resolved and unowned legacy records | All tickets |
| Assign tickets | Not implemented | Not implemented | Not implemented |
| Change ticket status | No | Yes | Yes |
| Change ticket priority | Not implemented | Not implemented | Not implemented |
| View hardware inventory | Assigned equipment only | Full inventory | Full inventory |
| Create/edit hardware records | No | Yes | Yes |
| Assign/manage equipment | No | Yes | Yes |
| Manage user roles/users/system settings | No | No; cannot grant administrator role or promote self | Yes, subject to audit and last-admin safeguards |
| View administrative dashboard data | No; only explicitly scoped personal data | Operational support data | Yes |

### Endpoint authorization matrix (current behavior and gaps)

The matrix records current authorization. Rows marked as not implemented are genuine gaps; the unmarked endpoints below are implemented.

| Endpoint or operation | Employee | Technician | Administrator |
| --- | --- | --- | --- |
| `POST /api/auth/register`, `POST /api/auth/login` | Public; registration creates employee only | Same | Same |
| `GET /api/auth/me` | Own account and role | Own account and role | Own account and role |
| `GET /api/tickets`, `GET /api/tickets/{id}` | Query restricted to own submitted tickets | Existing role-scoped access | Existing role-scoped access |
| `GET /api/technician/tickets`, `GET /api/technician/tickets/{id}` | Forbidden | All tickets initially | All tickets |
| `POST /api/tickets` | Yes; server assigns ownership | On-behalf flow TBD | On-behalf flow TBD |
| `PATCH /api/tickets/{id}/status` | Forbidden | Allowed | Allowed |
| Ticket assignment operations (not implemented) | Not available | Not available | Not available |
| Ticket priority changes (not implemented) | Not available | Not available | Not available |
| `GET /api/tickets/stats` | Forbidden | Operational counts | Operational counts |
| `GET /api/admin/dashboard/stats` | Forbidden | Forbidden | Aggregate ticket and hardware-asset counts |
| `GET /api/assets/my` | Own current assignments | Forbidden | Forbidden |
| `GET /api/assets`, `GET /api/assets/{id}` | Forbidden | Full inventory | Full inventory |
| `POST /api/assets`, `PATCH /api/assets/{id}` | Forbidden | Allowed | Allowed |
| Equipment assignment operations | Forbidden | Allowed | Allowed |
| User/role management operations | Forbidden | Forbidden | Allowed with audit and safeguards |

For role-protected operations, unauthenticated callers receive 401 and authenticated callers without the required role receive 403. Ownership-scoped reads return 404 when the record is not owned by that employee. These ticket and asset authorization behaviors are implemented; the matrix is a policy reference, not a claim that every row is future work.

### HELPDESK-48 initial technician queue

The technician management list initially includes every ticket, irrespective of status or whether it has a verified submitter. Legacy unowned tickets remain visible to technicians and administrators, but not to employees. No assignment-based filtering is possible until HELPDESK-50 adds assignment data; status-based queue filtering is deferred to HELPDESK-51. The dedicated technician routes are `GET /api/technician/tickets` and `GET /api/technician/tickets/{ticket_id}`. Responses use `TicketRead`: `title` is the subject and `created_at` is the submission date.

## Database implementation status

- **Implemented:** `users.role` is constrained to the three canonical values, and users have an active-account state checked during authentication.
- **Implemented:** `tickets.submitted_by_user_id` is a nullable owner foreign key so legacy tickets without verified ownership remain unowned. Requester text is not an ownership key.
- **Outstanding:** Ticket assignment to a technician is not implemented; a technician-assignment relationship and any corresponding audit trail remain future work.
- **Implemented:** `hardware_asset_assignments` stores assignment/return history and the actors involved. Role changes are recorded in the user-role audit table.

## Provisioning and security requirements

- **Initial administrator — implemented:** The operator-run bootstrap command requires verified approval, prompts for a password without echo, refuses to proceed when an administrator already exists, and records the bootstrap. Keep operational secrets out of source control and logs.
- **Registration and role changes — implemented:** Public registration is employee-only. Role changes are administrator-only, validated against the canonical roles, audited, and protected against removing the last active administrator.
- **Backend authorization — implemented:** Role dependencies and data-level owner filters protect the relevant routes. Roles come from the active database user, not client payloads or stale token claims; frontend controls are not an access-control boundary.
- **Ticket ownership — implemented:** New employee submissions set `submitted_by_user_id` from the authenticated user. Employee list/detail queries are owner-scoped; tickets without verified ownership remain unavailable to employees. Technician ticket assignment is outstanding and should validate active, eligible recipients if added.
- **Assigned equipment — implemented:** Hardware assignment history records the asset, employee, assigning actor, and assignment/return times. Do not treat free-text `assigned_employee` as an authorization key.
- **Audit and lifecycle — partially implemented:** Role changes are audited, and equipment assignment history records assignment/return actors. A broader audit trail for ticket status/priority changes and other sensitive operations remains outstanding; prefer deactivation over hard deletion.

## Database migration and legacy data

The original migration guidance remains relevant for future schema changes because `create_all()` does not alter existing tables. The role constraint and active-account state described above have already been implemented through versioned migrations. The historical preflight rationale remains important: when a future migration must normalize existing role data, review all distinct values, normalize only explicitly approved values, and stop for review on unknown values rather than guessing or silently granting privileges.

The nullable `submitted_by_user_id` ownership column is implemented. Existing ownership data must only be populated where a trustworthy account identifier exists (for example, an audited submission identity or a verified, unique email mapping). `requester` is arbitrary text and may be a name, shared mailbox, or another person's name; do not fuzzy-match names or assume it equals the logged-in user. Ambiguous/unmatched legacy tickets remain unowned and are excluded from employee queries. Preserve the original requester text for display and audit.

For legacy remediation, first produce a review-only report that links each candidate ticket to independent, verifiable evidence of the submitting account, such as a trusted historical user ID or an audited submission identity. An authorized reviewer must approve each proposed link before a separately audited correction records the ticket, user, evidence source, reviewer, and time. Requester text alone is never sufficient evidence. Tickets without unambiguous evidence remain unowned and inaccessible to employees; do not bulk-match or rewrite them automatically.

## Implementation areas and remaining work

- **Implemented backend:** canonical roles, active-user authentication, role dependencies, owner-scoped ticket reads, role-scoped asset routes, administrator user/role management, migrations, and role-change audits.
- **Implemented frontend:** role-aware navigation, employee ticket and assigned-equipment views, and administrator/technician interfaces. Backend checks remain authoritative.
- **Implemented tests:** backend role and ownership authorization, employee assignment scoping, role-management safeguards, and frontend role-specific workflows are covered by the existing suites.
- **Outstanding:** ticket assignment to technicians and related policy/audit behavior; any additional workflows or policies identified in the remaining decisions below.

## Original design decisions and remaining decisions

The following checklist preserves the original HELPDESK-31 design questions. Items 6 and 7 were resolved by HELPDESK-13 and are retained as historical references, not open work.

1. Decide whether the all-ticket initial queue should later be narrowed by assignment (HELPDESK-50) and/or status (HELPDESK-51).
2. Decide whether administrators may be ticket assignees and which roles may assign/reassign other technicians.
3. Decide whether technicians/admins may submit tickets on behalf of employees and how the true submitting account is recorded.
4. Define status transitions, reopening/cancellation rights, and whether any status is administrator-only. The current model has only Open, In Progress, and Resolved.
5. Decide whether employee ticket statistics are needed and which operational metrics technicians may see.
6. **Resolved (HELPDESK-13):** Employee access is limited to authenticated, self-scoped current equipment assignments; full inventory is staff-only.
7. **Resolved (HELPDESK-13):** Assignment history, reassignment, return, and recipient eligibility are implemented as described below.
8. Review role-change approval, audit retention, user deactivation, last-admin recovery, and the trusted source for the initial administrator as operational policy evolves.
9. Define how ambiguous legacy tickets are reviewed and whether unresolved records remain restricted indefinitely or are archived.

## HELPDESK-13 confirmed equipment assignment policy

The following decisions were confirmed for the equipment assignment implementation:

- Only active users with the `employee` role may receive hardware. Technicians and administrators may act as assigning or returning actors, but cannot be recipients.
- Employees may read only their current assignments through an authenticated, self-scoped endpoint. They cannot select another user ID or view assignment history. Assignment history is restricted to technicians and administrators.
- Store each assignment as a separate history row with the asset, employee, assigning actor, assignment timestamp, and nullable return actor/timestamp. Reassignment closes the prior row and creates the replacement in one transaction. A partial unique index permits at most one active assignment per asset.
- Assignment and return operations own the `Available`/`Assigned` transitions. Ordinary asset creation and patching cannot set `Assigned`. Retirement is allowed only when no active assignment exists.
- Preserve existing `HardwareAsset` rows and statuses. Do not infer assignment owners or backfill history from the separate legacy `Asset.assigned_employee` field. An existing `HardwareAsset` marked `Assigned` without a verified active assignment remains unchanged and requires manual staff reconciliation.
- The assignment schema and migration must accommodate startup's `Base.metadata.create_all()` before Alembic: fresh schemas may already contain the new model-created table when revision `20261212_03` runs.
