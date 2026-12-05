# Planned acceptance tests

These are planned tests. Use a controlled clock for time boundaries and real PostgreSQL for database and concurrency checks. Mark the concurrency tests with `pytest.mark.django_db(transaction=True)` so each worker can see committed setup data. Use an independent database connection per worker. Start workers together with a thread barrier and a timeout, and bound the request waits and PostgreSQL lock and statement times so a broken race test fails instead of hanging.

| ID | Rules | Acceptance criteria |
|---|---|---|
| T01 | 001–004,007,017,021,035 | Different weekday schedules, breaks, closed days, half-hour boundaries, full duration fits; reject invalid or overlapping seed periods. |
| T02 | 003,013,027,028,029 | Availability excludes booked and too-soon slots, valid past date empty, malformed date 400, local-date boundaries correct. |
| T03 | 004,007,012,025,030 | Exercise timestamp validation through both booking and rescheduling. Accept `2026-12-04T09:00:00+03:00` and `2026-12-04T06:00:00Z` in separate eligible cases and return the same UTC start. Reject `09:00:00` without an offset, `09:15:00+03:00`, and `09:00:01+03:00` on that date with 400. Also reject nonzero fractional seconds, outside-hours, past and too-soon starts. |
| T04 | 005,034 | Same patient and time with different doctors conflicts; duplicate active booking conflicts. |
| T05 | 004,005,007 | Run two races. First, two patients request the same doctor's slot, one using the Nairobi offset and one using the equivalent UTC timestamp. Then one patient requests the same start with two different doctors. In each race assert one 201, one 409, and exactly one active appointment for the contested doctor or patient and start. |
| T06 | 008,011,014,024 | Cancel with trimmed reason; reject blank/oversized reason, repeat cancel, at-start and past cancellation; release slot for rebooking. |
| T07 | 006,009,010,012,031 | Reschedule same doctor; reject cancelled/past source and invalid target; same valid slot is no-op; successful move preserves ID and releases old slot. |
| T08a | 005,031 | Attempt to reschedule into an already occupied slot. Assert 409, reload both rows and verify the original start, status and version are unchanged. Confirm the same appointment still holds the target slot. |
| T08b | 005,031 | Race a booking against a reschedule for a free target slot. Assert one success, one 409 and one active appointment at the target. Verify the original slot is released only if the reschedule wins. |
| T09 | 020,032,036 | Matching version succeeds. With a stale version, assert 409 and verify the appointment fields and version are unchanged by that request. Reject an invalid version. Omitting the version still enforces lifecycle and uniqueness rules. |
| T10 | 011,020,032 | Race two cancellations and expect one success and one 409. Race a cancellation against a reschedule using the same initial expected version and check that only one changes the appointment. Reload the row and confirm the final state and version match the successful write. |
| T11 | 012–016,025–027,030 | Exactly 60 minutes accepted on valid grid; test 59:59 and 60:01 by varying clock, offset conversion and no arbitrary horizon. |
| T12 | 018,023,033 | Seed twice without duplicates; stable UUIDs; existing bookings unchanged. |
| T13 | 022 | Upcoming BOOKED only, strictly future, chronological order. |
| T14 | 019,023 | Synthetic demo only; verify documented public-access limitation, no secrets or real patient data. |
| T15 | 029,036 | 400 malformed input, 404 missing entities, 409 state conflicts; cancelled past appointment returns state conflict. |
| T16 | Deployment | PR checks run without Azure deploy access. A successful `main` check publishes an image. With deployment enabled, GitHub deploys through OIDC and VM Run Command without inbound runner SSH. Two deploy jobs cannot run at once. Confirm the running image digest and public revision match the build, then check HTTPS, schema, seed discovery, readiness and smoke tests. Verify Krafthaus stays operational. |

Additional unit tests: shared time/slot validation, status transitions and error mapping. Verify unexpected integrity errors are not mapped to booking conflicts. Check concurrent requests without expected_version cannot violate invariants even if valid edits overwrite each other.

[pytest-django transaction tests](https://pytest-django.readthedocs.io/en/stable/database.html#testing-transactions)
