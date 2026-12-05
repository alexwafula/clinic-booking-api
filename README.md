# Clinic Booking API

The four core appointment operations and both bonuses are ready to run locally. See [what’s implemented](#implementation-status) and [how to run it in WSL](#run-in-wsl).

[Public Swagger UI](https://krafthaus-xhx54fiejsq7c.southafricanorth.cloudapp.azure.com/docs) · [OpenAPI schema](https://krafthaus-xhx54fiejsq7c.southafricanorth.cloudapp.azure.com/schema) · [Release readiness](https://krafthaus-xhx54fiejsq7c.southafricanorth.cloudapp.azure.com/health/ready)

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
| GET /patients/{id}/appointments | none | 200 array of future BOOKED appointments, ascending starts_at |

Appointment responses include id, doctor_id, patient_id, starts_at, ends_at, status, cancellation_reason, version and timestamps. Use read-only `GET /doctors` and `GET /patients` in Swagger to find demo IDs. Both return arrays of `id` and `name` pairs in name order. The application also exposes `/docs`, `/schema`, `/health/live` and `/health/ready`.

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

Cancellation and rescheduling accept an optional positive integer `expected_version`. A stale version returns `409 STALE_VERSION`. A cancelled appointment returns `409 APPOINTMENT_CANCELLED`. An appointment at or after its start returns `400 APPOINTMENT_ALREADY_STARTED` when it passes the state and version checks. Cancellation trims the reason and requires 1–500 characters.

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

The existing Ubuntu 24.04 Azure VM runs Nginx, PostgreSQL 17 and Krafthaus on port 5000. The clinic will use a dedicated database and role on the same PostgreSQL instance, plus its own Nginx hostname and TLS certificate. The Clinic container uses Linux host networking so Gunicorn can reach the existing loopback-only PostgreSQL listener. Gunicorn binds to port 8001 on loopback. Local Compose runs a separate PostgreSQL container.

![Pull request checks gate the merge to main. GitHub Actions builds an image, deploys it by digest through Azure OIDC and VM Run Command, and verifies clinic readiness and Krafthaus health.](docs/diagrams/deployment.png)

1. Protect `main` with required checks. Deploy jobs run only for protected `main` through a protected environment that restricts deployments to that branch. Pull request jobs have no Azure deployment permissions.
2. GitHub Actions uses short-lived OIDC credentials. The federated Azure identity is scoped to the target VM. Azure VM Run Command uses the VM agent, so the runner needs no inbound SSH route. Use one deployment at a time and allow active deployments to finish.
3. Deploy the exact published image digest. Apply clinic migrations and restart only the clinic container. Check the public readiness endpoint, confirm the running revision matches the image built for the merge, and smoke-test the clinic and Krafthaus.

**Shared VM trade-off.** Run Command executes with elevated privileges by default. Scoping the identity to this VM limits which VM it can reach, but commands on that VM can still affect Krafthaus. Before adopting this route in practice, verify Azure permissions, VM agent status and outbound Azure connectivity. Confirm the clinic port, DNS, TLS and database access. Restrict administrative SSH while retaining a tested access route. Back up the clinic database before risky migrations. If deployment fails, restore a previous compatible image. Schema rollback has its own reviewed procedure.

References: [GitHub Actions OIDC in Azure](https://learn.microsoft.com/en-us/azure/developer/github/connect-from-azure-openid-connect) and [Linux VM Run Command](https://learn.microsoft.com/en-us/azure/virtual-machines/linux/run-command).

### Growth and trade-offs

Start with one stateless application service and a relational database. Measure latency, throughput and errors before scaling. Additional application replicas can share PostgreSQL behind a load balancer; connection limits, indexing and backups must be reviewed as traffic grows. Future extensions include schedule exceptions, variable durations, authentication, audit history, idempotency keys and notifications (transactional outbox if needed). No cache, message broker or microservices are required for the initial workload.

## Implementation status

The implementation uses Django REST Framework and PostgreSQL 17. The migrations create the doctor, working period, patient and appointment tables. The seed command creates five doctors and three synthetic patients with stable IDs.

- **Availability.** Generates free 30-minute slots from Nairobi working periods and applies the booking notice. Valid past or closed dates return an empty list.
- **Booking.** Returns `201` with UTC timestamps. PostgreSQL prevents both doctor and patient conflicts, which return `409`.
- **Cancellation.** Saves the trimmed reason, increments the appointment version and releases the slot.
- **Rescheduling.** Keeps the appointment ID and doctor. Moving to a different slot increments the version. A valid request for the same time keeps the current version. If the target is occupied, the original booking is preserved.
- **Bonuses.** A configurable one-hour notice applies to booking and rescheduling and is reflected in availability. The patient endpoint lists future booked appointments in chronological order.

On 4 December 2026, all 79 tests passed on Ubuntu 24.04 in WSL with PostgreSQL 17. These include the original 20 booking tests and coverage for slot generation, stale versions, rollback and concurrent changes. Django checks, migration consistency and Ruff also passed. An HTTP smoke test from Windows confirmed the booking appeared in upcoming appointments, a stale cancellation returned `409`, and a successful cancellation released the slot.

The local Swagger UI is at [http://localhost:8001/docs](http://localhost:8001/docs), with its OpenAPI schema at `/schema`. Use the seeded IDs in the demo workflow to try the endpoints. `/health/live` checks the process. `/health/ready` checks PostgreSQL and reports the running Git revision.

On 5 December 2026, all 88 tests passed against PostgreSQL in WSL. The expanded suite checks the OpenAPI contract, database readiness and cancellation rollback after a write. The competing booking and edit tests continue to use independent PostgreSQL connections.

GitHub Actions checks pull requests against PostgreSQL 17 and smoke-tests the Docker image. The PostgreSQL check is required on `main`. CI also tests that a failed HTTPS probe restores the previous Clinic container.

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

### Try the demo workflow

Open a second Ubuntu terminal while the server is running. The seed command prints the IDs for all five doctors and three demo patients. This example uses Dr. Acacia and Demo Patient A.

```bash
base_url=http://127.0.0.1:8001
doctor_id=00000000-0000-4000-8001-000000000001
patient_id=00000000-0000-4000-8002-000000000001
day=$(TZ=Africa/Nairobi date -d 'next Monday' +%F)

curl -i "$base_url/doctors/$doctor_id/availability?date=$day"
curl -i "$base_url/appointments" \
  -H 'Content-Type: application/json' \
  -d "{\"doctor_id\":\"$doctor_id\",\"patient_id\":\"$patient_id\",\"starts_at\":\"${day}T09:00:00+03:00\"}"
curl -i "$base_url/patients/$patient_id/appointments"
```

A successful booking returns `201` and starts at version `1`. The example uses 09:00 Nairobi time, then moves the booking to 09:30. Pick free slots from availability if those times are already taken. Paste the returned appointment ID below. Rescheduling returns version `2`, which the cancellation request uses.

```bash
appointment_id=PASTE_BOOKING_ID_HERE

curl -i -X PATCH "$base_url/appointments/$appointment_id/reschedule" \
  -H 'Content-Type: application/json' \
  -d "{\"starts_at\":\"${day}T09:30:00+03:00\",\"expected_version\":1}"
curl -i -X PATCH "$base_url/appointments/$appointment_id/cancel" \
  -H 'Content-Type: application/json' \
  -d '{"reason":"Schedule changed","expected_version":2}'
```

Repeat the availability request to see the released slot and the patient request to see that the cancelled booking has left the upcoming list. Running `seed_demo` again preserves existing bookings.

### Run the checks

Run these from the project folder with the Python environment active and PostgreSQL running.

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py spectacular --validate --fail-on-warn --file /tmp/clinic-openapi.yml
python manage.py collectstatic --noinput
python -m pytest
python -m ruff check .
```

The test runner creates a separate temporary PostgreSQL database. The local database role needs permission to create that test database, which the Compose defaults provide.

### Build and run the release image locally

Run these in WSL with the Compose PostgreSQL database migrated and seeded. Stop the Django development server if it is using port 8001. The release image runs Gunicorn as a non-root user on loopback and uses the host network to reach PostgreSQL.

```bash
revision=$(git rev-parse HEAD)
sudo docker build --build-arg "VCS_REF=$revision" -t clinic-booking-api:local .
sudo docker run --rm --network host \
  -e DJANGO_SECRET_KEY=local-container-demo-only \
  -e POSTGRES_PASSWORD=clinic-local-only \
  clinic-booking-api:local
```

From a second WSL terminal, run `bash scripts/check-release.sh http://127.0.0.1:8001 "$(git rev-parse HEAD)"` to check readiness, revision, Swagger assets and a seeded doctor.

### Azure deployment workflow

The [Clinic Azure delivery workflow](.github/workflows/deploy.yml) supports a manual OIDC and Run Command preflight on protected `main`. Automatic deployment requires a ready VM and an explicit enable flag. The [deployment guide](docs/deployment.md) lists the current prerequisites and release checks.
