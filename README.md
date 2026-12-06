# Clinic Booking API

The four core appointment operations and both bonuses are deployed on Azure and available over HTTPS. See [what’s implemented](#implementation-status) and [how to run it in WSL](#run-in-wsl).

[Public Swagger UI](https://krafthaus-xhx54fiejsq7c.southafricanorth.cloudapp.azure.com/docs) · [OpenAPI schema](https://krafthaus-xhx54fiejsq7c.southafricanorth.cloudapp.azure.com/schema) · [Release readiness](https://krafthaus-xhx54fiejsq7c.southafricanorth.cloudapp.azure.com/health/ready)

## Section 1 — System design

**Initial design frozen on 2 December 2026.** This section describes the planned release.

### Problem and scope

A small clinic with five doctors needs an API for booking appointments. Patients can see a doctor's available 30-minute slots, book one, cancel with a reason or move to another slot with the same doctor.

The first release covers the four required operations and both bonuses: upcoming patient appointments and a one-hour booking lead time. PostgreSQL prevents a doctor or patient from holding two active appointments at the same time. Clients can pass the appointment version to detect stale edits. Reviewers use Swagger UI and synthetic patients. Registration, patient-level authorization, a custom frontend, clinical records, payments, reminders and leave management are outside this assessment's scope.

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

Swagger documents the endpoints under `/api/v1`. Prefix the paths in the table with `/api/v1` for new clients. The original paths still work for existing clients and match the assessment. Both sets accept and return JSON without trailing slashes. Path IDs are UUIDs. Availability takes a Nairobi calendar date in `YYYY-MM-DD`, and response timestamps use ISO 8601 in UTC.

| Method and path | Input | Success |
|---|---|---|
| POST /appointments | doctor_id, patient_id, starts_at | 201 appointment |
| GET /doctors/{id}/availability | date query parameter | 200 doctor_id, date, slots (starts_at, ends_at) |
| PATCH /appointments/{id}/cancel | reason, optional expected_version | 200 appointment |
| PATCH /appointments/{id}/reschedule | starts_at, optional expected_version | 200 appointment |
| GET /patients/{id}/appointments | optional doctor_id and ordering query parameters | 200 array of future BOOKED appointments, ascending starts_at by default |

Use read-only `GET /api/v1/doctors` and `GET /api/v1/patients` in Swagger to find demo IDs. Both return `id` and `name` pairs in name order by default. Use `id=<uuid>` for an exact match, `search=acacia` for a case-insensitive name match, and `ordering=name`, `-name`, `id` or `-id` to sort. Filters can be combined.

Upcoming appointments are sorted by `starts_at` by default. Supply `doctor_id=<uuid>` to filter by doctor and `ordering=-starts_at` to reverse the order. Unmatched filters return an empty array. Invalid query values return `400` with field details.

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

Errors include a stable `error.code`, a human-readable `error.message` and an `error.hint` explaining how to recover. Invalid fields are identified in `error.details`. For example, if another request takes the slot, `409 SLOT_ALREADY_BOOKED` tells you to refresh availability and choose a different slot.

HTTP `400` covers malformed input and invalid time rules. `401` covers missing or invalid tokens when required. `404` identifies unknown entities, `405` identifies unsupported methods, and `429` includes a `Retry-After` header. Report the `X-Request-ID` response header if you need help with a failure. For a cancelled past appointment, cancellation state takes precedence over time rules. If a concurrent booking violates both uniqueness constraints, either conflict code can apply. After `409 STALE_VERSION`, fetch the current appointment version before retrying the edit.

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

The synthetic demo allows anonymous use by default. Set `CLINIC_REQUIRE_AUTHENTICATION=1` to require a provisioned DRF token on business endpoints. Clients send `Authorization: Token <token>` over HTTPS. Provision a separate Django user and token for each reviewer with `manage.py shell` and `manage.py drf_create_token <username>`. The same credential works in Swagger’s **Authorize** dialog with the `Token` prefix. Docs and health endpoints stay public. Tokens grant access to synthetic records across the demo. Patient-level authorization and audit controls would be required for real healthcare data.

Business endpoints share configurable limits across their versioned and original paths. The defaults are 120 reads and 30 writes per minute per authenticated user or anonymous IP. Set `CLINIC_READ_RATE` and `CLINIC_WRITE_RATE` to override them. A file-based cache shares state across the workers of one container. Concurrent requests can overshoot these application limits. [DRF throttling](https://www.django-rest-framework.org/api-guide/throttling/)

Swagger is served on the API origin. For a separate browser frontend, set `CLINIC_CORS_ALLOWED_ORIGINS` to a comma-separated list of exact origins with scheme, host and port where applicable. Allowed origins can read `X-Request-ID` and `Retry-After`. Cookie credentials are disabled.

Each API response carries a server-generated `X-Request-ID`. Application logs record that ID, the route template, method, status and latency. Look up a reported ID in `docker logs --since 30m clinic-booking-api`, or check `/api/v1/health/live` for process health and `/api/v1/health/ready` for PostgreSQL connectivity and the running revision.

### Deployment and CI/CD

The Ubuntu 24.04 Azure VM runs Nginx, PostgreSQL 17 and Krafthaus on port 5000. Clinic uses a dedicated database and role on the same PostgreSQL instance, with its own Nginx site and TLS certificate on the VM’s existing Azure hostname. The Clinic container uses Linux host networking so Gunicorn can reach the existing loopback-only PostgreSQL listener. Gunicorn binds to port 8001 on loopback. Local Compose runs a separate PostgreSQL container.

![Pull request checks gate the merge to main. GitHub Actions builds an image, deploys it by digest through Azure OIDC and VM Run Command, and verifies clinic readiness and Krafthaus health.](docs/diagrams/deployment.png)

1. Protected `main` requires a pull request and a passing PostgreSQL CI check. After a merge passes CI on `main`, GitHub Actions publishes the image and deploys it through the `clinic-production` environment. Pull request jobs have no Azure deployment permissions.
2. GitHub Actions uses short-lived OIDC credentials. The federated Azure identity is scoped to the target VM. Azure VM Run Command uses the VM agent, so the runner needs no inbound SSH route. Deployments run one at a time.
3. The workflow deploys the published image digest, applies Clinic migrations and restarts the Clinic container. It verifies the running revision over public HTTPS and smoke-tests Clinic and Krafthaus.

**Shared VM trade-off.** Run Command executes with elevated privileges on the shared VM, so commands there can also affect Krafthaus. The rollout verified Azure permissions, the VM agent, outbound connectivity, the Clinic port, DNS, TLS and database access. Back up the Clinic database before risky migrations. Release rollback restores the previous container. Schema recovery follows a separate procedure.

References: [GitHub Actions OIDC in Azure](https://learn.microsoft.com/en-us/azure/developer/github/connect-from-azure-openid-connect) and [Linux VM Run Command](https://learn.microsoft.com/en-us/azure/virtual-machines/linux/run-command).

### Growth and trade-offs

Start with one application service and a relational database. Measure latency, throughput and errors before scaling. Additional replicas can share PostgreSQL behind a load balancer and would need a shared cache for consistent throttling. Future extensions include schedule exceptions, variable durations, patient-level authorization, audit history, idempotency keys and notifications.

## Implementation status

The implementation uses Django REST Framework and PostgreSQL 17. The migrations create the doctor, working period, patient and appointment tables. The seed command creates five doctors and three synthetic patients with stable IDs.

- **Availability.** Generates free 30-minute slots from Nairobi working periods and applies the booking notice. Valid past or closed dates return an empty list.
- **Booking.** Returns `201` with UTC timestamps. PostgreSQL prevents both doctor and patient conflicts, which return `409`.
- **Cancellation.** Saves the trimmed reason, increments the appointment version and releases the slot.
- **Rescheduling.** Keeps the appointment ID and doctor. Moving to a different slot increments the version. A valid request for the same time keeps the current version. If the target is occupied, the original booking is preserved.
- **Bonuses.** A configurable one-hour notice applies to booking and rescheduling and is reflected in availability. The patient endpoint lists future booked appointments in chronological order.

On 4 December 2026, all 79 tests passed on Ubuntu 24.04 in WSL with PostgreSQL 17. These include the original 20 booking tests and coverage for slot generation, stale versions, rollback and concurrent changes. Django checks, migration consistency and Ruff also passed. An HTTP smoke test from Windows confirmed the booking appeared in upcoming appointments, a stale cancellation returned `409`, and a successful cancellation released the slot.

Local Swagger shows serializer-backed request and response examples. For a live booking request, use a future slot returned by availability and the seeded IDs in the demo workflow. For an edit, use the appointment ID and version returned by the last successful operation. [Local Swagger UI](http://localhost:8001/api/v1/docs) · [Local OpenAPI schema](http://localhost:8001/api/v1/schema)

On 6 December 2026, all 96 tests passed against PostgreSQL in WSL. The suite covers the OpenAPI contract, the original and versioned routes, token authentication, throttling, CORS, request IDs, discovery queries and rollback. Competing booking and edit tests use independent PostgreSQL connections.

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
base_url=http://127.0.0.1:8001/api/v1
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

The [Clinic Azure delivery workflow](.github/workflows/deploy.yml) supports a manual OIDC and Run Command preflight on protected `main`. Automatic deployment is enabled. The [deployment guide](docs/deployment.md) records the verified release, VM configuration and rollback checks.
