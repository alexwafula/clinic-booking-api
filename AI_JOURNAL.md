# AI usage journal

Started 2 December 2026. Entries 001–019 retrospectively summarize the design conversation. Later entries record implementation requests and observed results.

| Entry | Activity | Contribution and outcome |
|---|---|---|
| 001 | Requirements analysis | User researched system design; AI identified missing concurrency, testing and time rules. |
| 002 | Framework selection | AI initially recommended FastAPI; user researched alternatives and selected DRF based on integrated tooling and Laravel familiarity. AI clarified performance and enterprise claims. |
| 003 | Prior candidate reference | User found https://github.com/akariri79/Savannah-Informatics-Backend-Assessment; AI reviewed patterns and possible weaknesses. Findings not independently reproduced; reference only, no code copied into this design. |
| 004 | Scope | User chose backend-only rather than optional custom UI. |
| 005 | Infrastructure | User chose Azure and suggested existing Krafthaus VM; AI proposed isolation. |
| 006 | Concurrency | AI proposed partial uniqueness, atomic writes and row locks; verification pending. |
| 007 | VM inspection | User supplied read-only diagnostic results; AI identified container networking considerations. |
| 008 | Stack | User confirmed PostgreSQL, modular monolith, Django ORM, Docker, GitHub Actions and pytest. |
| 009 | Versioning | User proposed versioning from previous experience; AI distinguished stale edits from database races. |
| 010 | Research | AI provided transaction isolation and OpenAPI research guidance. |
| 011 | Transactions | User accepted AI transaction recommendation while retaining versioning. Optional expected version proposed. |
| 012 | Infrastructure simplification | User chose existing PostgreSQL and necessary Docker packages. Networking remains unverified. |
| 013 | Documentation | User chose Swagger; AI proposed drf-spectacular. |
| 014 | Ambiguities | AI proposed 22 business decisions for user review. |
| 015 | Cross-model review | User brought a second model's critique; it reinforced patient uniqueness and added boundary, seed, datetime and error details. |
| 016 | Error semantics | Second model suggested 422; AI recommended retaining DRF 400. User confirmed original codes. Both alternatives valid. |
| 017 | Traceability | Second model proposed separate decisions document; AI added test matrix. |
| 018 | Final design approval | User accepted 22 recommendations and refinements, requested clean README. AI explained optional versioning, UUID limitations and host networking, then drafted initial design files. |
| 019 | Pre-implementation design critique (2 December 2026) | The user asked for another review. The initial draft required timezone-aware input, transaction tests and a secure deploy route, but left how to enforce them incomplete. AI checked official DRF, pytest-django and Microsoft documentation and proposed a strict shared datetime field, separate concurrency and rollback tests, and Azure OIDC with VM Run Command. The user approved the refinements and added a timed thread barrier and shared VM safeguards. The design was amended and frozen. Application behavior and Azure deployment feasibility remain unverified. |

## Entry 020 — Appointment workflow implementation (4 December 2026)

The user supplied the implementation checklist, including the instruction “Verify rollback when target slot is occupied.” The user requested version checks, concurrent modification tests and documentation alongside the four remaining endpoints.

AI implemented date-based availability, cancellation, rescheduling and the upcoming appointments bonus using the existing models. It reused the booking timestamp validator and PostgreSQL conflict handling for rescheduling. Cancellation and rescheduling lock the appointment before checking its state and version. The rollback tests reread both rows after a conflict and verify that the original start, status and version are preserved.

Verification on Ubuntu 24.04 in WSL with PostgreSQL 17 passed all 79 tests, including the original 20. The concurrency tests covered competing cancellations, cancellation racing a reschedule and booking racing a reschedule. Django and Ruff passed and Django detected no migration changes. In a Windows HTTP smoke test, the synthetic booking appeared in the upcoming list, a reschedule advanced its version, a stale cancellation returned `409`, and a valid cancellation removed it from the list and released its slot.

## Entry 021 — Verification and delivery (5 December 2026)

The user scoped this session to tests, Swagger, Docker, GitHub Actions and Azure OIDC with VM Run Command. AI added an OpenAPI contract, Swagger UI with bundled assets, and health checks. It built a non-root Gunicorn image and configured a PostgreSQL-backed CI job.

The expanded suite passed all 88 cases locally against PostgreSQL. An injected failure after saving a cancellation verified that PostgreSQL rolled back its status, reason and version. Schema validation, Django, migration consistency and Ruff also passed. The first local test run found the WSL database service was down. Starting the local Compose service resolved the connection errors.

The first GitHub run caught an executable-file mismatch that WSL did not expose. `manage.py` had a shebang, but Git stored it without the executable bit. The fix records the executable mode in Git, keeping Ruff's Linux check active.

AI verified that the Azure VM agent was ready and configured a managed identity federated to the main-only GitHub production environment. GitHub rejected branch protection on the private repository under the current plan. The identity was restricted to VM reads for OIDC verification. The automatic release requires branch protection, and the Azure operator can test Run Command separately.

GitHub's first OIDC attempt failed because the issued subject included the immutable owner and repository IDs. AI checked the runner log against GitHub repository metadata, corrected the Entra credential and verified the rerun. The user then chose public visibility, which the assessment allows. AI audited the tracked history and Actions logs before making the repository public and requiring a passing PostgreSQL check and a pull request on `main`.

## Entry 022 — Public HTTPS and release verification (5 December 2026)

The user asked for the public deployment, automatic releases, read-only doctor and patient discovery, and rollback after a failed public HTTPS check. They required preserving Krafthaus DNS.

AI added discovery to Swagger and kept the previous Clinic container until public verification completes. The 90-test suite passed locally. GitHub CI reproduced a failed HTTPS probe and verified that rollback restored the exact prior container ID.

The first Nginx configuration hit the server-name hash limit for the existing Azure hostname. AI scoped an anchored name match to the Clinic site and checked the HTTP challenge before issuing the certificate. The first protected-main release passed OIDC, image pull, public readiness, Swagger, discovery and Krafthaus checks. The Clinic image stayed private and the VM used an encrypted job credential for its pull.

## Reflection evidence still needed

- Record AI use during deployment and reflection.
- Record a genuine wrong or incomplete AI output, how it was detected and corrected. No verified example selected yet; differing valid HTTP conventions are not an error.
- Identify two genuinely independent decisions with the user's own reasoning. User-led decisions informed by AI should not be described as entirely AI-free.
- Record test results, commits and deployment evidence as they occur.
