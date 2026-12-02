# AI usage journal

Started 2 December 2026. This is a retrospective record of the design conversation, not a verbatim prompt transcript. Implementation and verification are pending. Preserve exact prompts and observed outcomes for later entries where available.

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

## Reflection evidence still needed

- Record AI use during implementation, deployment and reflection, not only design.
- Preserve an actual prompt and verified improvement (candidate: concurrency design critique).
- Record a genuine wrong or incomplete AI output, how it was detected and corrected. No verified example selected yet; differing valid HTTP conventions are not an error.
- Identify two genuinely independent decisions with the user's own reasoning. User-led decisions informed by AI should not be described as entirely AI-free.
- Record test results, commits and deployment evidence as they occur.
