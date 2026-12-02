# Business and architecture decisions

Initial design frozen on 2 December 2026. The assessment specifies four core endpoints, fixed 30-minute slots and two bonuses. These decisions resolve ambiguities and record how the clinic API will work.

| ID | Decision | Rationale |
|---|---|---|
| BR-001 | Individual weekday schedules | Doctors have different working hours. |
| BR-002 | Multiple non-overlapping same-day working periods | Supports breaks. |
| BR-003 | Dynamically generate slots | Avoid redundant unbooked records. |
| BR-004 | Clock half-hour grid, including schedule boundaries | Fixed slots cannot overlap at distinct starts. |
| BR-005 | Prevent simultaneous patient appointments | Patient cannot attend two doctors at once. |
| BR-006 | Reschedule with same doctor | Changing doctor requires cancel and rebook. |
| BR-007 | Fixed 30-minute duration | Explicit assessment requirement. |
| BR-008 | Reject cancellation at or after start | Preserve history. |
| BR-009 | Reject rescheduling at or after start | Preserve history. |
| BR-010 | Same-slot reschedule succeeds without mutation after normal validation | Avoid unnecessary writes. |
| BR-011 | Retain CANCELLED records | Preserve reasons and history. |
| BR-012 | Apply lead time to booking and rescheduling | Consistent rules. |
| BR-013 | Availability excludes past and too-soon slots | Return bookable doctor slots. |
| BR-014 | No minimum cancellation notice beyond start boundary | Avoid unspecified restriction. |
| BR-015 | No arbitrary maximum booking horizon | Avoid unspecified restriction. |
| BR-016 | Nairobi calendar, UTC persistence | Clear temporal semantics. |
| BR-017 | Defer holidays and leave | Keep scope focused. |
| BR-018 | Seed synthetic patients | Registration outside scope. |
| BR-019 | Public synthetic demo, no patient auth | Explicit production limitation. |
| BR-020 | Optional expected version | Opt-in stale-edit protection. |
| BR-021 | Fixed seeded schedules during demo | Avoid schedule-edit races. |
| BR-022 | Upcoming BOOKED appointments, strictly future, ascending | Bonus endpoint. |
| BR-023 | UUID doctor, patient and appointment IDs | Less predictable identifiers, not authorization. |
| BR-024 | Trimmed cancellation reason, 1–500 characters | Meaningful bounded input. |
| BR-025 | ISO 8601 timestamp input with an explicit offset or `Z` | Booking and rescheduling use the same DRF field to reject missing offsets before timezone normalization. |
| BR-026 | UTC output | Consistent instant representation. |
| BR-027 | Availability date is Nairobi local date | Align with working hours. |
| BR-028 | Valid past date returns 200 and empty slots | Valid query with no results. |
| BR-029 | Malformed date returns 400 | DRF validation convention. |
| BR-030 | Configurable lead time, default 60 minutes inclusive | Explicit boundary. |
| BR-031 | Reschedule updates same row | Preserve identity; audit history deferred. |
| BR-032 | Optional positive integer expected_version | Compare after row lock; increment only on mutation. |
| BR-033 | Idempotent seed command with stable IDs | Repeatable setup; never reset existing bookings on redeploy. |
| BR-034 | Duplicate booking retry returns 409 while original is active | No duplicate active booking; full idempotency deferred. |
| BR-035 | Far-future bookings use current weekly schedule | Date overrides and schedule-change reconciliation deferred. |
| BR-036 | Validation order: input, existence, state, version, time, conflicts | Predictable errors; simultaneous constraint conflicts need not have deterministic precedence. |

## Architectural alternatives

- Django REST Framework over FastAPI: integrated ecosystem and familiarity with Laravel conventions, not a claim of superior inherent performance.
- PostgreSQL over SQLite: production-like transaction semantics and conditional uniqueness. Modular monolith over microservices: fewer operational dependencies.
- Dynamic slots over stored slots: avoid synchronization. Fixed grid over variable intervals: simple equality constraints; exclusion constraints if variable durations arrive.
- Read Committed with constraints and selective locks over Serializable: smaller retry burden; relies on stated invariants. Optional versioning adds stale-intent detection, not a substitute for locking.
- HTTP 400 over 422: DRF convention; both are defensible. Use 409 for state conflicts.
- Reuse the existing Azure VM to use its available capacity. Linux host networking reaches the current loopback-only PostgreSQL listener and reduces network isolation. Verify it before deploying.
- Swagger UI over custom frontend: interactive contract without unrelated UI development.

## Deployment authentication

GitHub Actions will sign in to Azure using short-lived OIDC credentials. Bind federation to a protected GitHub environment that permits only the protected `main` branch. Give the deploy job Azure access scoped to the clinic's target VM. Pull request workflows get no deployment access. The deploy job uses Azure VM Run Command through the VM agent, which removes the need for inbound SSH from GitHub-hosted runners.

Serialize deployments and let active deployments finish. Use the immutable digest published for the merge, run clinic migrations, and restart the clinic container. Verify the public readiness endpoint, running revision, clinic smoke tests and Krafthaus health.

Run Command runs with elevated privileges by default. VM scope limits which VM the identity can reach. On that VM, an elevated command can still affect Krafthaus. Verify Azure permissions, VM agent health and outbound Azure connectivity before enabling the deployment workflow. Feasibility remains pending.

[Azure OIDC setup](https://learn.microsoft.com/en-us/azure/developer/github/connect-from-azure-openid-connect) · [Linux VM Run Command](https://learn.microsoft.com/en-us/azure/virtual-machines/linux/run-command)
