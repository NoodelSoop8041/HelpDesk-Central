# HelpDesk-Central
Internal IT Help Desk and Asset Management System


## Project Description

HelpDesk Central is an internal IT help desk and asset management system designed to streamline IT support operations. The application will provide a centralized platform for submitting, tracking, and managing support tickets while helping IT staff organize and maintain company technology assets.

The goal is to improve communication between employees and IT personnel, increase visibility into support requests, and simplify IT asset management.

## Planned Technology Stack

- **Frontend:** React with Vite, initially using JavaScript, with CSS for styling
- **Backend:** Python with FastAPI
- **Database:** PostgreSQL
- **ORM and validation:** SQLAlchemy and Pydantic
- **Containerization:** Docker and Docker Compose
- **Testing:** Pytest for backend functionality; an appropriate frontend testing framework as needed
- **CI/CD:** GitHub Actions
- **Deployment target:** Google Cloud Run
- **Version control:** Git and GitHub

## MVP Scope

- Display ticket statistics on a dashboard.
- Create, list, and view support tickets.
- Update ticket status and assign ticket priorities.
- Browse the IT asset inventory and register assets.
- Persist application data in PostgreSQL.

The application is being developed incrementally. The ticket API persists tickets in PostgreSQL, and the dashboard displays live ticket data. Employee registration, login, and a basic asset inventory are available.

## Run Locally with Docker Compose

1. Copy `.env.example` to `.env`, replace the sample PostgreSQL password, and set a random JWT secret.
   In PowerShell, run `Copy-Item .env.example .env`.
   Generate a secret with `py -c "import secrets; print(secrets.token_urlsafe(48))"` and assign its output to `JWT_SECRET_KEY` in `.env`. Do not commit `.env` or share the generated secret.
2. Start the services from the repository root:

   ```sh
   docker compose up --build
   ```

3. Open the frontend at <http://localhost:5173>. The backend health endpoint is at <http://localhost:8000/health>, and its interactive API documentation is at <http://localhost:8000/docs>.

The Compose setup starts the React/Vite frontend, FastAPI backend, and PostgreSQL database. The database uses a named Docker volume so its data remains across container restarts. Stop the services with `docker compose down`.

### Access from another device on your network

The default CORS allowlist supports `localhost` and `127.0.0.1`. To open the app from another device, use the host computer's LAN IPv4 address (not a Docker container IP such as `172.19.0.4`) and add it to `.env`. For example:

```env
CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173,http://192.168.1.20:5173
VITE_API_URL=http://192.168.1.20:8000
```

Replace `192.168.1.20` with the host address shown by `ipconfig`. Recreate the frontend and backend so they load the updated values:

```sh
docker compose up -d --force-recreate backend frontend
```

The host firewall must also allow inbound connections on ports 5173 and 8000. Only add origins you control; the API does not use a wildcard CORS policy.

To run FastAPI directly on your host instead, install the packages from `backend/requirements.txt`, make sure PostgreSQL is reachable from the host, and set its URL before starting Uvicorn. For example, in PowerShell:

```powershell
Set-Location backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:DATABASE_URL = "postgresql+psycopg://<user>:<password>@localhost:5432/<database>"
uvicorn app.main:app --reload
```

Replace the URL placeholders with the values for your local PostgreSQL instance. The API fails at startup if `DATABASE_URL` is unset.

## Automated Tests

### Prerequisites and test environment

- Docker Desktop or Docker Engine with the Docker Compose v2 plugin.
- Python 3.9 or newer to launch the test runner.
- Internet access the first time Docker needs to download the project or PostgreSQL images.

Host-installed Pytest and Node.js are not required. The test runner builds and runs the existing backend and frontend containers. It creates a unique Compose project with a disposable PostgreSQL 16 test database backed by container `tmpfs`; it does not use the development `postgres_data` volume or require the application `.env` file. PostgreSQL migration and concurrency tests run against that database and create temporary schemas that the tests drop during cleanup.

Run commands from the repository root.

### Unified test command

Windows PowerShell:

```powershell
py scripts\run_tests.py
```

macOS, Linux, or Windows with `python` on `PATH`:

```sh
python scripts/run_tests.py
```

The runner executes backend Pytest (including PostgreSQL integration tests) and frontend Vitest, prints each suite's results and a final summary, and returns a nonzero exit code if either suite or test-project cleanup fails. Both suites are attempted even if the first fails.

### Run one suite

```powershell
py scripts\run_tests.py --backend-only
py scripts\run_tests.py --frontend-only
```

Use `python scripts/run_tests.py --backend-only` or `python scripts/run_tests.py --frontend-only` on systems where the launcher is `python`.

### Database testing requirements

The unified and backend-only commands start their own PostgreSQL container; no external database URL is needed. The container has no persistent test-data volume and is removed by the runner after execution. Do not point PostgreSQL integration tests at a development or production database.

When running Pytest directly from `backend`, the standard API/model tests use an in-memory SQLite database. PostgreSQL migration and concurrency tests require `HELPDESK_TEST_POSTGRES_URL` to be set **before Pytest starts** to a dedicated disposable PostgreSQL database whose user can create and drop schemas. Without it, those marked tests are skipped; Pytest reports the skipped cases and reasons with `-rs`.

### Interpreting results

Pytest and Vitest print their individual passed/failed counts. The runner's final summary reports each suite as `PASSED`, `FAILED`, or `NOT RUN`; any failed suite returns a nonzero process exit code. A skipped test is not a pass—review its reason, especially when running Pytest directly rather than through the unified runner.

### GitHub Actions

The `CI` workflow runs `python scripts/run_tests.py` on pushes to `main` and pull requests targeting `main`. It uses the same isolated PostgreSQL test database and Docker-built backend/frontend dependencies as the local unified command. Workflow logs and suite results are available from the repository's Actions tab.

## Ticket API

The API is available at `http://localhost:8000`; interactive Swagger documentation is available at <http://localhost:8000/docs>.

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/api/tickets` | List tickets, newest first |
| `GET` | `/api/tickets/{ticket_id}` | Retrieve a ticket |
| `POST` | `/api/tickets` | Create a ticket |
| `PATCH` | `/api/tickets/{ticket_id}/status` | Change a ticket's status |
| `GET` | `/api/tickets/stats` | Get total and per-status counts |

Ticket creation requires `title`, `description`, and `requester`. `priority` is optional and defaults to `Medium`. Allowed priorities are `Low`, `Medium`, and `High`. New tickets default to `Open`; allowed statuses are `Open`, `In Progress`, and `Resolved`. Missing or invalid request fields return HTTP 422, and endpoints for a missing ticket return HTTP 404.

Example requests (run from PowerShell using `curl.exe`):

```powershell
curl.exe -X POST http://localhost:8000/api/tickets -H "Content-Type: application/json" -d '{"title":"Wi-Fi issue","description":"Connection drops after login.","requester":"Alex User","priority":"High"}'
curl.exe http://localhost:8000/api/tickets
curl.exe http://localhost:8000/api/tickets/1
curl.exe -X PATCH http://localhost:8000/api/tickets/1/status -H "Content-Type: application/json" -d '{"status":"In Progress"}'
curl.exe http://localhost:8000/api/tickets/stats
```

## Employee Registration API

`POST /api/auth/register` registers an employee account. The request requires `full_name`, a valid `email`, and a password between 8 and 128 characters. Email addresses are trimmed and lowercased, and duplicate addresses return HTTP 409. The role is assigned as `employee`; client-supplied extra fields such as `role` are rejected. Passwords are stored as Argon2id hashes and are never included in the response.

Example request:

```powershell
curl.exe -X POST http://localhost:8000/api/auth/register -H "Content-Type: application/json" -d '{"full_name":"Riley Employee","email":"riley.employee@example.com","password":"Strong-test-password-23"}'
```

Example response:

```json
{
  "id": 1,
  "full_name": "Riley Employee",
  "email": "riley.employee@example.com",
  "role": "employee",
  "created_at": "2026-11-22T21:00:00Z"
}
```

The backend runs versioned Alembic migrations before starting. On an existing installation, take a database backup and review the user-role preflight output before upgrading. Only `employee`, `technician`, and `administrator` are accepted; unknown or null role values stop the migration without rewriting user records. Resolve such records through an explicitly reviewed operational process, then rerun the migration. The migration adds the role constraint, an active-account flag, and role-change audit records.

Run a migration manually from `backend` with the same `DATABASE_URL` used by the API:

```powershell
python -m app.migrate
```

### Administrator provisioning and role management

Public registration always creates an `employee`; extra role fields are rejected. Do not grant roles by directly editing JWT claims. An operator must verify the request and approval reference through the organization's established process, then provision the initial administrator interactively from `backend`:

```powershell
python -m app.admin_cli bootstrap-admin --email admin@example.com --full-name "Approved Administrator" --verified-by operator@example.com --approval-reference CHANGE-123
```

For a new account, the command prompts for and confirms a password without echoing it. It then requires an exact typed confirmation, records the verification and approval reference in the audit table, and refuses to proceed if any administrator already exists. Promoting an existing active employee requires the same approval and confirmation and preserves that employee's password. Never put passwords in command-line arguments or source control.

For local-development professor assessment, `admin@email.com` is the designated active Administrator account. Its password is `AdminPassword`. 

The administrator-only `GET /api/admin/users` endpoint lists user accounts without password hashes. `PATCH /api/admin/users/{user_id}/role` accepts one of `employee`, `technician`, or `administrator` and a required audit reason. Both endpoints require an authenticated administrator; role changes are read from the database on each request, so existing tokens do not retain stale role privileges. The API prevents demoting the last active administrator. These are user-management endpoints; ticket and asset authorization is enforced by the corresponding API routers. Employees can read only their own submitted tickets and current equipment assignments, while technicians and administrators retain staff access to ticket operations and asset inventory/assignment management.

Administrators can use the `/admin/users` page to review account roles and active status and submit role changes. The interface requires a reason and a separate confirmation before sending a change to the API.

The administrator-only `GET /api/admin/dashboard/stats` endpoint returns aggregate ticket counts (`total_tickets`, `open_tickets`, `in_progress_tickets`, and `resolved_tickets`) and hardware inventory counts (`total_hardware_assets`, `available_assets`, `assigned_assets`, and `retired_assets`). It does not return individual ticket, asset, or user records. Administrators can view these totals at `/admin/dashboard`.

## Employee Login API

`POST /api/auth/login` accepts a normalized email address and password. Valid credentials return a signed JWT access token; invalid email or password returns the same HTTP 401 response. The token includes the user ID as `sub`, plus `iat` and `exp` claims. The default lifetime is 30 minutes.

Example request:

```powershell
curl.exe -X POST http://localhost:8000/api/auth/login -H "Content-Type: application/json" -d '{"email":"riley.employee@example.com","password":"<account-password>"}'
```

Example response:

```json
{
  "access_token": "<signed JWT>",
  "token_type": "bearer",
  "expires_in": 1800
}
```

Configure `JWT_SECRET_KEY` with a randomly generated value of at least 32 characters. `JWT_ALGORITHM` defaults to `HS256` (only HMAC SHA-2 algorithms are accepted), and `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` defaults to `30` and must be between 1 and 1440. If the secret is missing or invalid, login and token-authenticated dependencies return HTTP 503; ticket endpoints and other unrelated API functionality remain available.

Protected routes use the current active user and role loaded from the database, not role claims in the bearer token. Send a token using `Authorization: Bearer <access_token>`. Missing, invalid, or inactive credentials return HTTP 401; authenticated users without the required role receive HTTP 403.

Ticket creation requires an active employee account. Employees may submit tickets at the default `Medium` priority and can list and read only tickets whose `submitted_by_user_id` matches their authenticated account through `GET /api/tickets` and `GET /api/tickets/{ticket_id}`. Employee list results are ordered newest first (creation time, then ID) and are not paginated. Requests for another employee's ticket return HTTP 404. Legacy tickets without a verified submitter remain unowned and are intentionally excluded from employee results. Technicians and administrators retain all-ticket access; ticket statistics and status changes remain staff-only. Technician and administrator on-behalf ticket creation remains unavailable pending a product decision.

## Asset Inventory

Open <http://localhost:5173/assets> or select **Assets** in the dashboard navigation to view and register IT equipment. Each hardware asset has a device type, manufacturer, model, unique serial number, status, and creation/update timestamps. The first four fields are required. The default status is `Available`; accepted statuses are `Available`, `Assigned`, and `Retired`. Staff can assign, reassign, and return equipment; employees can view only their current assignments through `GET /api/assets/my`. Employees cannot view the full inventory or assignment history.

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/api/assets` | List assets |
| `POST` | `/api/assets` | Create an asset |
| `GET` | `/api/assets/{asset_id}` | Retrieve an asset |
| `PATCH` | `/api/assets/{asset_id}` | Update the provided asset fields |
| `GET` | `/api/assets/my` | List the authenticated employee's current assignments |
| `GET` | `/api/assets/eligible-employees` | List eligible employee recipients for staff |
| `POST` | `/api/assets/{asset_id}/assignments` | Assign an available asset to an employee |
| `POST` | `/api/assets/{asset_id}/assignments/{assignment_id}/reassign` | Reassign equipment and retain assignment history |
| `POST` | `/api/assets/{asset_id}/assignments/{assignment_id}/return` | Return an assigned asset |
| `GET` | `/api/assets/{asset_id}/assignments` | Retrieve assignment history for staff |

Missing or blank required values and unsupported statuses return HTTP 422. Duplicate serial numbers return HTTP 409, and requests for an unknown asset ID return HTTP 404. Full inventory reads, asset creation/update, eligible-recipient lookup, and assignment management/history require a technician or administrator account. `GET /api/assets/my` is employee-only and returns only current assignments for the authenticated employee.

Example requests (run from PowerShell using `curl.exe`):

```powershell
curl.exe -X POST http://localhost:8000/api/assets -H "Authorization: Bearer YOUR_ACCESS_TOKEN" -H "Content-Type: application/json" -d '{"device_type":"Laptop","manufacturer":"Lenovo","model":"ThinkPad T14","serial_number":"SN-1001"}'
curl.exe http://localhost:8000/api/assets
curl.exe -X PATCH http://localhost:8000/api/assets/1 -H "Authorization: Bearer YOUR_ACCESS_TOKEN" -H "Content-Type: application/json" -d '{"status":"Retired"}'
```

The `hardware_assets` table is created by the existing SQLAlchemy `create_all` startup initialization. Existing records in the older `assets` table are not migrated automatically and are not returned by these hardware asset endpoints. `create_all` is not a general schema migration tool, so a migration strategy is needed to move existing inventory records or make future schema changes.

## Frontend Login

Open <http://localhost:5173/login> to log in with an employee account. The employee dashboard lists the account's submitted tickets, and the **My tickets** navigation entry opens the dedicated `/my-tickets` route. Use the profile menu to log out; the current session is also cleared when the API rejects the token or its reported expiration time is reached.

The frontend keeps the bearer token in tab-scoped `sessionStorage` because the backend currently issues tokens in JSON and does not provide secure HttpOnly cookies. JavaScript running on the page can read this token, so `sessionStorage` does not protect it from cross-site scripting (XSS). For production, prefer a backend-managed `Secure`, `HttpOnly`, appropriately `SameSite` cookie and add the corresponding CSRF protections.

## Google Cloud Deployment

HelpDesk Central has been manually deployed to Google Cloud Run as part of the Unit 12 MVP deployment attempt.

### Deployment Services

| Service | URL |
|---|---|
| Frontend | https://helpdesk-frontend-1004901622672.us-central1.run.app |
| Backend | https://helpdesk-backend-1004901622672.us-central1.run.app |
| Backend API Documentation | https://helpdesk-backend-1004901622672.us-central1.run.app/docs |

- **Deployment platform:** Google Cloud Run
- **Region:** `us-central1`
- **Deployment approach:** Docker image builds through Google Cloud Build, then deployment to the existing Cloud Run services
- **Backend Cloud Build file:** `cloudbuild-backend.yaml`
- **Frontend Cloud Build file:** `cloudbuild-frontend.yaml`

The backend uses `PORT` (8080 by default) and runs `python -m app.migrate` before Uvicorn. A missing `DATABASE_URL`, failed database connection, or migration error stops startup; migrations are not silently skipped. `DATABASE_URL` must be a SQLAlchemy URL using the installed `psycopg` driver, normally `postgresql+psycopg://USER:PASSWORD@HOST:5432/DATABASE`. SQLite remains supported for local development and tests. The repository does not identify a production database host or Cloud SQL instance connection name.

The application does not require `JWT_SECRET_KEY` to import or start, but login and token-authenticated requests fail with HTTP 503 unless it is configured with at least 32 characters. Keep the existing production key when updating the service so current tokens are not invalidated. The frontend build embeds `VITE_API_URL=https://helpdesk-backend-1004901622672.us-central1.run.app`. Backend CORS is configured for `https://helpdesk-frontend-1004901622672.us-central1.run.app`.

Create or verify Secret Manager secrets for the database URL and JWT signing key. The secret resource names must be passed as Cloud Build substitutions; the deployment file contains no credential values. The Cloud Run runtime service account (not merely the Cloud Build service account) needs `roles/secretmanager.secretAccessor` on both secrets. The Cloud Build service account needs permission to push to the configured image registry, `roles/run.admin`, and `roles/iam.serviceAccountUser` on the selected Cloud Run runtime service account.

```powershell
gcloud builds submit --project tactical-runway-515604-i6 `
  --substitutions=_DATABASE_URL_SECRET=YOUR_EXISTING_DATABASE_URL_SECRET,_JWT_SECRET_KEY_SECRET=YOUR_EXISTING_JWT_SECRET `
  --config cloudbuild-backend.yaml .
gcloud builds submit --project tactical-runway-515604-i6 --config cloudbuild-frontend.yaml .
```

The substitution values above are Secret Manager **secret names**, not secret values. If the secrets do not exist, have an authorized operator create them using the existing production database URL and JWT key; do not generate or replace a production JWT key without confirming token and key-rotation impact.

For a Cloud SQL PostgreSQL database, no instance details are currently recorded in this repository. Before deployment, obtain its exact `PROJECT:REGION:INSTANCE` connection name, database name, user, and the existing Cloud Run runtime service account. Grant that service account `roles/cloudsql.client` on the project and attach the instance to the service. Store a URL such as `postgresql+psycopg://USER:PASSWORD@/DATABASE?host=/cloudsql/PROJECT:REGION:INSTANCE` as the `DATABASE_URL` secret (URL-encode special characters in credentials). If the database is a directly reachable PostgreSQL service instead, use its host and port in the normal URL and do not attach Cloud SQL.

Only when Cloud SQL is confirmed, attach the known instance:

```powershell
gcloud run services update helpdesk-backend `
  --region us-central1 `
  --add-cloudsql-instances PROJECT:REGION:INSTANCE
```

The backend Cloud Build configuration does not set `--allow-unauthenticated` and therefore does not attempt to modify service IAM during deployment. This avoids the reported IAM-policy update failure and preserves existing service access. Since browser requests go directly to the API, Cloud Run must allow unauthenticated invocation for the frontend architecture to work; that makes the service network-accessible, while application authentication/authorization still protects protected API operations. Do not grant `allUsers` automatically. If invocation is currently blocked, an authorized administrator must decide whether to add the service-level `roles/run.invoker` binding for `allUsers`. The deploying principal needs Cloud Run deployment permissions; changing IAM policy requires permission to set the service IAM policy and must be approved separately.

After deployment, verify both service endpoints and the browser-to-API CORS origin:

```powershell
curl.exe https://helpdesk-backend-1004901622672.us-central1.run.app/health
curl.exe -I https://helpdesk-frontend-1004901622672.us-central1.run.app/
```

No Google Cloud credentials were available during local validation, so these steps do not claim that production secrets, database connectivity, Cloud SQL attachment, IAM, or service health have been verified in Google Cloud.

## AI-Assisted Development

AI tools were used throughout development to assist with implementation, troubleshooting, testing, planning, and documentation.

- **GitHub Copilot:** Assisted with implementation, code generation, debugging, and test development within the development environment.
- **ChatGPT:** Assisted with project planning, architecture review, troubleshooting, deployment guidance, code review, and documentation.

AI-generated suggestions were reviewed and tested where applicable. Implementation and deployment status are documented based on actual testing and verification rather than AI-generated claims.

## Known Limitations

- Ticket viewing and management remain intentionally basic for the MVP.
- Full Google Cloud application functionality has not yet been verified.
- Production database connectivity and frontend-to-backend integration require additional verification.
- The current frontend token storage approach uses `sessionStorage` and is not suitable for a security-sensitive production environment without additional protections.
- Database schema changes must use Alembic migrations; `create_all` is not a migration mechanism for existing installations.
