# Clinic Booking API

The booking endpoint is ready to run locally. See [what’s implemented](#implementation-status) and [how to run it in WSL](#run-in-wsl).

## Section 1 — System design

**Initial design frozen on 2 December 2026.** This section describes the planned release.

### Problem and scope

A small clinic with five doctors needs an API for booking appointments. Patients can see a doctor's available 30-minute slots, book one, cancel with a reason or move to another slot with the same doctor.

The first release covers the four required operations and both bonuses: upcoming patient appointments and a one-hour booking lead time. PostgreSQL prevents a doctor or patient from holding two active appointments at the same time. Clients can pass the appointment version to detect stale edits. Reviewers use Swagger UI and synthetic patients. Registration, production authentication, a custom frontend, clinical records, payments, reminders and leave management are outside this assessment's scope.

### Key decisions

| Area | Decision and rationale | Trade-off |
|---|---|---|
| Framework | Django REST Framework and Django ORM. Built-in migrations and conventions familiar from Laravel reduce setup work. | More framework conventions to learn than with FastAPI. |
| Architecture | Modular monolith with HTTP, service and persistence responsibilities. | Deploy and scale together initially; avoids distributed-system overhead. |
| Database | PostgreSQL 17, foreign keys, transactions and conditional unique constraints. | Requires a database service; SQLite is not representative of production concurrency. |
| Scheduling | Individual weekly working periods, fixed half-hour grid, dynamically derived availability. | No stored empty slots or date-specific overrides; weekly schedule is assumed stable. |
| Lifecycle | BOOKED and CANCELLED; reschedule updates the same record. | No clinical attendance or full rescheduling audit history. |
| Time | Check schedules in Africa/Nairobi and store timestamps in UTC. Require an offset on input and default to 60 minutes' booking notice. | The availability date uses the clinic calendar. Appointment timestamps represent exact instants. |
| Concurrency | PostgreSQL Read Committed, atomic writes, partial unique constraints, appointment row locks and an optional expected version. | A client that omits the version can overwrite an earlier valid edit. Variable durations would need different constraints. |
| Delivery | Docker, GitHub Actions, existing Azure VM, Nginx and PostgreSQL; OpenAPI via drf-spectacular and Swagger UI. | Shared VM is a single point of failure; host networking reduces network isolation. |

See [detailed decisions](docs/decisions.md), the [planned test matrix](docs/test-matrix.md) and the [editable Mermaid source](docs/diagrams/mermaid.md).
The [AI journal](AI_JOURNAL.md) records the design work for the final reflection.

### How a request is handled

![The client connects to Nginx over HTTPS. Nginx proxies to the clinic API, which uses Django ORM to access PostgreSQL.](docs/diagrams/request-flow.png)

Views and serializers handle HTTP and input validation. Services apply clinic rules and decide what changes together in one transaction. Django ORM reads and writes the clinic database. Availability, booking and rescheduling use the same scheduling rules.

### Data model

![A doctor has working periods. Each appointment belongs to one doctor and one patient.](docs/diagrams/data-model.png)

A doctor can have several working periods, including separate morning and afternoon periods. Each appointment belongs to one doctor and one patient. Availability is calculated from the working periods and active appointments.

| Entity | Proposed fields |
|---|---|
| Doctor | UUID id, name |
| WorkingPeriod | id, doctor FK, weekday, start_time, end_time |
| Patient | UUID id, name |
| Appointment | UUID id, doctor FK, patient FK, starts_at, status, cancellation_reason, version, created_at, updated_at |

An appointment's end is its start plus 30 minutes. Seeded working periods must start and end on the half-hour grid on the same day. Periods can touch but cannot overlap, and each end must follow its start. Validate schedules when seeding them. The first release uses fixed schedules.

Foreign keys protect referenced doctors and patients from deletion. Database checks enforce valid statuses and positive versions. Two conditional unique constraints apply to `BOOKED` rows only, one for `(doctor_id, starts_at)` and one for `(patient_id, starts_at)`. Check whether the patient constraint's index covers upcoming appointments before adding a separate index.

### Lifecycle and scheduling

![Booking sets the status to BOOKED. Rescheduling keeps that status. Cancellation before the start releases the slot and keeps the cancelled record.](docs/diagrams/appointment-lifecycle.png)

- **Availability.** Generate half-hour slots for the requested Nairobi date. Each slot must fit completely within one working period. Exclude booked doctor slots and slots that start sooner than the booking lead time. A valid past date returns an empty list. The result can change before a patient books.
- **Booking and rescheduling.** The default lead time is 60 minutes, inclusive. Use one reading of the clock for the operation after taking any required appointment lock. The database decides whether the slot is still available when the write happens.
- **Cancellation.** A patient can cancel before the appointment starts. At or after the start, the appointment cannot be cancelled or rescheduled. A cancelled appointment cannot be changed again.

### API contract

Endpoints accept and return JSON. Path IDs are UUIDs. The paths below work without trailing slashes. The availability query uses a Nairobi calendar date in `YYYY-MM-DD`. Response timestamps use ISO 8601 in UTC.

| Method and path | Input | Success |
|---|---|---|
| POST /appointments | doctor_id, patient_id, starts_at | 201 appointment |
| GET /doctors/{id}/availability | date query parameter | 200 doctor_id, date, slots (starts_at, ends_at) |
| PATCH /appointments/{id}/cancel | reason, optional expected_version | 200 appointment |
| PATCH /appointments/{id}/reschedule | starts_at, optional expected_version | 200 appointment |
| GET /patients/{id}/appointments | none | 200 upcoming BOOKED appointments, ascending starts_at |

Appointment responses include id, doctor_id, patient_id, starts_at, ends_at, status, cancellation_reason, version and timestamps. Provide read-only doctor and synthetic patient discovery endpoints for reviewers, plus `/docs`, `/schema`, `/health/live` and `/health/ready`. Seed five doctors and synthetic patients with stable identifiers; document those identifiers before submission.

#### Appointment timestamps

Booking and rescheduling share one DRF datetime field. It checks the raw input for `Z` or an explicit UTC offset before DRF can supply a default timezone. The shared scheduling validator checks the half-hour grid and working hours in Nairobi time. Accepted timestamps are stored and returned in UTC.

These examples assume a working period and an available slot with enough lead time.

| Example `starts_at` | Expected result |
|---|---|
| `2026-12-04T09:00:00+03:00` | Eligible. Normalizes to `2026-12-04T06:00:00Z`. |
| `2026-12-04T06:00:00Z` | Eligible. Refers to the same slot as the first example. |
| `2026-12-04T09:00:00` | `400` because the offset is missing. |
| `2026-12-04T09:15:00+03:00` | `400` because the start is off the half-hour grid. |
| `2026-12-04T09:00:01+03:00` | `400` because the start has nonzero seconds. |

#### Errors

Errors use `{"error":{"code":"SLOT_ALREADY_BOOKED","message":"The selected slot is no longer available."}}` with optional field details. HTTP 400 covers malformed input and time/business validation; 404 unknown entities; 409 occupied slots, patient overlap, cancelled state or stale version; 405 unsupported method; 500 unexpected errors; 503 failed readiness. If throttling is enabled, use 429. Validate input shape first, then existence, state, version, time rules and conflicts. For a cancelled past appointment, cancellation state takes precedence over time rules. Constraint races may report either applicable conflict when both constraints fail.

### Transaction design

PostgreSQL uses Read Committed. The partial unique constraints prevent conflicting writes even if two requests see the same free slot. Row locks serialize updates to a single appointment.

* Booking: validate references and slot rules, insert inside an atomic transaction. Translate known uniqueness violations into 409 after rollback; do not disguise unrelated database errors.
* Cancellation: lock the appointment with `select_for_update()` inside `transaction.atomic()`, validate state, optional expected version, time and reason, then set CANCELLED and increment version. The slot is released on commit.
* Rescheduling: lock the same appointment, validate state/version and new slot, update the same row and increment version. If the target conflicts, rollback preserves the original booking. Same-slot requests still validate but do not write or increment version.
* Both conditional unique constraints remain authoritative even when clients omit expected_version. Version checking detects stale intent, not slot conflicts. Without it, later valid edits may overwrite earlier edits.

The fixed 30-minute grid makes equality of start times sufficient to detect overlapping active appointments. Variable durations would require range-based overlap enforcement, such as PostgreSQL exclusion constraints. Keep transactions short; handle transient deadlocks with a documented retryable response or bounded retry if needed, without treating them as slot conflicts.

### Quality and security

Use pytest and real PostgreSQL. Concurrency tests use `pytest.mark.django_db(transaction=True)`, independent connections and a thread barrier with a timeout. Test reschedule rollback separately against a slot that is already occupied, then reread both rows to check that their state was preserved. Use a controlled clock for the booking boundaries. See the [test matrix](docs/test-matrix.md) for the expected results and the CI checks.

Use HTTPS, environment-based secrets, least-privilege database credentials, non-root container execution, DEBUG disabled and sanitized errors/logs. UUIDs reduce predictable enumeration but do not authorize access. The public demo contains synthetic data only and does not establish patient ownership; do not use it for real healthcare data. Production would require authentication, authorization, audit controls and a privacy/security review. Log request IDs, status and duration without request bodies or patient data. Liveness checks process health; readiness checks database connectivity.

### Deployment and CI/CD plan

The existing Ubuntu 24.04 Azure VM runs Nginx, PostgreSQL 17 and Krafthaus on port 5000. The clinic will use a dedicated database and role on the same PostgreSQL instance, plus its own Nginx hostname and TLS certificate. Production Compose will use Linux host networking so Gunicorn can reach the existing loopback-only PostgreSQL listener. Gunicorn will bind to an unused loopback port, with 8001 as the candidate. Docker and Compose still need to be installed on the VM. Local Compose will use a separate PostgreSQL container on a private network.

![Pull request checks gate the merge to main. GitHub Actions builds an image, deploys it by digest through Azure OIDC and VM Run Command, and verifies clinic readiness and Krafthaus health.](docs/diagrams/deployment.png)

1. Protect `main` with required checks. Deploy jobs run only for protected `main` through a protected environment that restricts deployments to that branch. Pull request jobs have no Azure deployment permissions.
2. GitHub Actions uses short-lived OIDC credentials. The federated Azure identity is scoped to the target VM. Azure VM Run Command uses the VM agent, so the runner needs no inbound SSH route. Use one deployment at a time and allow active deployments to finish.
3. Deploy the exact published image digest. Apply clinic migrations and restart only the clinic container. Check the public readiness endpoint, confirm the running revision matches the image built for the merge, and smoke-test the clinic and Krafthaus.

**Shared VM trade-off.** Run Command executes with elevated privileges by default. Scoping the identity to this VM limits which VM it can reach, but commands on that VM can still affect Krafthaus. Before adopting this route in practice, verify Azure permissions, VM agent status and outbound Azure connectivity. Confirm the clinic port, DNS, TLS and database access. Restrict administrative SSH while retaining a tested access route. Back up the clinic database before risky migrations. If deployment fails, restore a previous compatible image. Schema rollback has its own reviewed procedure.

References: [GitHub Actions OIDC in Azure](https://learn.microsoft.com/en-us/azure/developer/github/connect-from-azure-openid-connect) and [Linux VM Run Command](https://learn.microsoft.com/en-us/azure/virtual-machines/linux/run-command).

### Growth and trade-offs

Start with one stateless application service and a relational database. Measure latency, throughput and errors before scaling. Additional application replicas can share PostgreSQL behind a load balancer; connection limits, indexing and backups must be reviewed as traffic grows. Future extensions include schedule exceptions, variable durations, authentication, audit history, idempotency keys and notifications (transactional outbox if needed). No cache, message broker or microservices are required for the initial workload.

## Implementation status

The first slice sets up Django REST Framework and PostgreSQL 17, creates the doctor, working period, patient and appointment tables through migrations, and seeds five doctors and three synthetic patients with stable IDs.

`POST /appointments` requires an explicit UTC offset, checks the doctor's Nairobi schedule and enforces the one-hour booking notice. A successful booking returns `201` with UTC timestamps. PostgreSQL prevents conflicting doctor and patient bookings, and the API returns `409` when either constraint is hit.

On 3 December 2026, all 20 tests passed on Ubuntu 24.04 in WSL against PostgreSQL 17. The suite covers timestamp validation, the lead-time boundary, seed reruns and concurrent booking for both doctors and patients. Django checks, migration consistency and Ruff passed. A smoke test from Windows returned `201` for a booking and `409` for a repeat.

Upcoming work includes availability, cancellation, rescheduling and upcoming patient appointments. Discovery, API docs, health checks and deployment are also planned.

## Local development

### Run in WSL

Use Ubuntu 24.04 on WSL with Python 3.12. Install the system dependencies once inside Ubuntu.

```bash
sudo apt update
sudo apt install python3-venv docker.io docker-compose-v2 postgresql-client curl
sudo systemctl start docker
```

From the project folder in Ubuntu or the VS Code WSL terminal, create the Python environment in your Linux home directory and start the database.

```bash
python3 -m venv "$HOME/.venvs/clinic-booking-api"
source "$HOME/.venvs/clinic-booking-api/bin/activate"
python -m pip install -r requirements-dev.txt
sudo docker compose up -d --wait db
python manage.py migrate
python manage.py seed_demo
python manage.py runserver 127.0.0.1:8001
```

The API is reachable from Windows at `http://localhost:8001`. The Compose database uses PostgreSQL 17 on `127.0.0.1:55432` with the development defaults in `compose.yaml`. If your Ubuntu user already has Docker access, you can omit `sudo` from the Compose command. For a separate local PostgreSQL instance, set `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_DB`, `POSTGRES_USER` and `POSTGRES_PASSWORD` in the shell.

### Book a demo appointment

The seed command prints the stable IDs for all five doctors and three demo patients. This request uses Dr. Acacia and Demo Patient A. Replace `YYYY-MM-DD` with a future weekday when 09:00 Nairobi time is at least one hour away.

```bash
curl -i http://127.0.0.1:8001/appointments \
  -H 'Content-Type: application/json' \
  -d '{"doctor_id":"00000000-0000-4000-8001-000000000001","patient_id":"00000000-0000-4000-8002-000000000001","starts_at":"YYYY-MM-DDT09:00:00+03:00"}'
```

A successful booking returns `201`. A repeat for the same doctor slot returns `409`. Running `seed_demo` again preserves the booking.

### Check the booking slice

Run these from the project folder with the Python environment active and PostgreSQL running.

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python -m pytest
python -m ruff check .
```

The test runner creates a separate temporary PostgreSQL database. The local database role needs permission to create that test database, which the Compose defaults provide.
