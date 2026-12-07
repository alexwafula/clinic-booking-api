# Clinic Booking API

A Django REST Framework and PostgreSQL API for booking, cancelling, and rescheduling 30-minute clinic appointments. The Azure demo includes all four required operations and both bonuses.

[Live Swagger UI](https://krafthaus-xhx54fiejsq7c.southafricanorth.cloudapp.azure.com/api/v1/docs) · [OpenAPI schema](https://krafthaus-xhx54fiejsq7c.southafricanorth.cloudapp.azure.com/api/v1/schema) · [Release readiness](https://krafthaus-xhx54fiejsq7c.southafricanorth.cloudapp.azure.com/api/v1/health/ready) · [Section 4 AI reflection](AI_JOURNAL.md#section-4-ai-reflection)

## Try the live demo

Leave **Authorize** blank and use synthetic data. Open an endpoint in Swagger and select **Try it out**, then **Execute**.

1. **Find a slot.** Call `GET /api/v1/doctors/{doctor_id}/availability` with a doctor from the table below and a future working date in `YYYY-MM-DD` (Nairobi calendar). Copy a free slot’s `starts_at`. The API returns UTC, so `06:00Z` is 09:00 in Nairobi.
2. **Book.** Send `POST /api/v1/appointments` with the `doctor_id`, a demo `patient_id`, and the slot’s `starts_at`. Copy the appointment `id` and `version` from the live **Server response** under `201`. Swagger’s **Example Value** uses sample IDs and times.
3. **View.** Call `GET /api/v1/patients/{patient_id}/appointments`. The earliest upcoming booking appears first. An empty array means there are no matching future bookings.
4. **Reschedule.** Use the same appointment ID with `PATCH /api/v1/appointments/{appointment_id}/reschedule`. Set `starts_at` to another free slot with that doctor and `expected_version` to the current version. Check that the original slot becomes available again.
5. **Cancel.** Call `PATCH /api/v1/appointments/{appointment_id}/cancel` with a fictitious `reason` and the latest `expected_version`. The status becomes `CANCELLED`, the slot is released, and the booking leaves the upcoming list.

### Demo records

| Doctor | UUID | Nairobi working hours |
|---|---|---|
| Dr. Acacia | `00000000-0000-4000-8001-000000000001` | Mon–Fri 09:00–12:00 and 13:00–16:00 |
| Dr. Baobab | `00000000-0000-4000-8001-000000000002` | Mon–Fri 08:30–12:30 |
| Dr. Cedar | `00000000-0000-4000-8001-000000000003` | Mon, Wed, Fri 10:00–15:00 |
| Dr. Jacaranda | `00000000-0000-4000-8001-000000000004` | Tue, Thu, Sat 08:00–11:30 |
| Dr. Olive | `00000000-0000-4000-8001-000000000005` | Mon–Fri 12:00–17:00 |

| Patient | UUID |
|---|---|
| Demo Patient A | `00000000-0000-4000-8002-000000000001` |
| Demo Patient B | `00000000-0000-4000-8002-000000000002` |
| Demo Patient C | `00000000-0000-4000-8002-000000000003` |

The discovery endpoints also list these records. [Doctors](https://krafthaus-xhx54fiejsq7c.southafricanorth.cloudapp.azure.com/api/v1/doctors) · [Patients](https://krafthaus-xhx54fiejsq7c.southafricanorth.cloudapp.azure.com/api/v1/patients)

## Run locally

- **macOS.** Run `brew install python@3.12` and start Docker Desktop. [Homebrew Python](https://formulae.brew.sh/formula/python@3.12) · [Docker Desktop for Mac](https://docs.docker.com/desktop/setup/install/mac-install/)
- **Ubuntu 24.04 or Ubuntu on WSL.** Run `sudo apt update`, then `sudo apt install python3.12-venv docker.io docker-compose-v2` and `sudo systemctl start docker`. Run the following commands inside Ubuntu. Use `sudo` for Docker commands if your user requires it. On other Linux distributions, install Python 3.12 with venv support and Docker with Compose v2.

```bash
git clone https://github.com/alexwafula/clinic-booking-api.git
cd clinic-booking-api
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
docker compose up -d --wait db
python manage.py migrate
python manage.py seed_demo
python manage.py runserver 127.0.0.1:8001
```

Compose publishes PostgreSQL 17 on `127.0.0.1:55432` with development credentials. The API runs in the local Python environment. The setup was exercised on Ubuntu 24.04 in WSL, and the macOS prerequisites follow the linked install guides. [Local Swagger UI](http://127.0.0.1:8001/api/v1/docs)

## System design

The project recorded the models, decisions, and trade-offs before implementation. [Initial design commit](https://github.com/alexwafula/clinic-booking-api/commit/8150bc8) · [Detailed decisions](docs/decisions.md)

![HTTPS requests pass through Nginx to the API, which uses Django ORM to reach PostgreSQL.](docs/diagrams/request-flow.png)

Django REST Framework was chosen for its integrated validation and testing tools, with Django ORM providing persistence and migrations. Views and serializers handle HTTP and input validation. Appointment services apply scheduling rules and manage transactions. A modular monolith keeps deployment simple for five doctors and scales as one service.

![Doctors have working periods. Appointments connect doctors and patients.](docs/diagrams/data-model.png)

- **Availability.** Each doctor has weekly working periods. The API derives free half-hour slots that fit inside one period and excludes booked slots and starts less than 60 minutes away. Fixed weekly schedules keep slot generation simple. Date-specific exceptions would need an additional model.
- **Time.** Booking and rescheduling require an explicit UTC offset and a half-hour boundary in Nairobi. The API stores and returns UTC. Working periods and the availability date use `Africa/Nairobi`.
- **Concurrency.** PostgreSQL conditional unique constraints protect each doctor and patient from double booking. Cancellation and rescheduling lock the appointment row inside a transaction. An occupied reschedule target rolls back the change and preserves the original booking. Variable-length appointments would require overlap checks.
- **Lifecycle.** A move keeps the appointment ID and increments the version. A valid same-slot request leaves the version at its current value. Cancellation before the start releases the slot. The optional `expected_version` detects edits based on a stale response.

![Booking creates a BOOKED appointment. Rescheduling keeps it BOOKED. Cancellation moves it to CANCELLED.](docs/diagrams/appointment-lifecycle.png)

## API behavior

Swagger documents the `/api/v1` routes with drf-spectacular and serializer-backed examples. The original unversioned routes remain available and match the assessment. Upcoming bookings can be filtered by `doctor_id` or sorted latest first with `ordering=-starts_at`. Doctor and patient discovery support exact `id` filters, name search, and ordering.

| Status | Meaning and next step |
|---|---|
| `400` | Correct the input using `error.hint` and any field details. |
| `401` | Supply a valid token if authentication is required. |
| `404` | Check that the UUID came from discovery or a live appointment response. |
| `409` | Refresh availability if a slot was taken. For `STALE_VERSION`, check the current booking before retrying. A cancelled appointment requires a new booking. |
| `429` | Wait for the number of seconds in `Retry-After`. |

The synthetic demo is public. Operators can require tokens with `CLINIC_REQUIRE_AUTHENTICATION=1`. Default application limits are 120 reads and 30 writes per minute per user or IP. Cross-origin browser access uses an explicit origin allowlist. Report `X-Request-ID` when raising an issue. The same ID appears in structured logs with the route, status, and latency. [Operator configuration](docs/deployment.md#api-access-and-observability)

## Verification and deployment

**96 tests passed** against PostgreSQL 17 in WSL. Coverage includes conflicting bookings, concurrent edits, transaction rollback, and the OpenAPI contract. With the local virtual environment active and PostgreSQL running:

```bash
python -m ruff check .
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py spectacular --validate --fail-on-warn --file /tmp/clinic-openapi.yml
python manage.py collectstatic --noinput
python -m pytest
```

![GitHub Actions tests pull requests, then deploys tested main revisions to Azure and verifies HTTPS.](docs/diagrams/deployment.png)

GitHub Actions runs the PostgreSQL suite and Docker smoke checks on pull requests. After a merge to protected `main` passes CI, the delivery workflow publishes the image and deploys it by digest through Azure OIDC and VM Run Command. It applies Clinic migrations and verifies the public HTTPS revision. A failed public check restores the previous Clinic container. Clinic has a dedicated database and Nginx site on the shared VM. Sharing the VM lowers infrastructure overhead and ties both applications to the same host.

[CI workflow](.github/workflows/ci.yml) · [Delivery workflow](.github/workflows/deploy.yml) · [Deployment and local release-image guide](docs/deployment.md) · [Test matrix](docs/test-matrix.md) · [Editable diagram source](docs/diagrams/mermaid.md)
