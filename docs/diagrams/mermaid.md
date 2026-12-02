# Mermaid diagram source

The README embeds rendered PNGs. To update a diagram, edit its source below, render it with Mermaid, and replace the matching PNG in this directory.

## Request flow

```text
flowchart LR
    Client["API client<br/>or Swagger UI"] -->|HTTPS| Nginx["Nginx<br/>Azure VM"]
    Nginx -->|Local proxy| Clinic["Clinic API<br/>Django REST Framework"]
    Clinic -->|Django ORM| DB[("Clinic database<br/>PostgreSQL 17")]
```

## Data model

```text
erDiagram
    DOCTOR ||..o{ WORKING_PERIOD : "sets hours"
    DOCTOR ||..o{ APPOINTMENT : "sees patient at"
    PATIENT ||..o{ APPOINTMENT : books
```

## Appointment lifecycle

```text
stateDiagram-v2
    [*] --> BOOKED: Book an eligible slot
    BOOKED --> BOOKED: Reschedule
    BOOKED --> CANCELLED: Cancel before start
    note right of CANCELLED
        Keep the record and reason.
        Release the slot on commit.
    end note
```

## Deployment

```text
flowchart TD
    PR["Pull request<br/>Ruff, migration checks and pytest"]
    PR -->|Merge after required checks| Build["Protected main<br/>Build and publish image"]
    Build --> Azure["Azure OIDC<br/>VM Run Command"]
    Azure --> Update["Deploy by digest<br/>Migrate and restart clinic"]
    Update --> Verify["Verify revision and readiness<br/>Smoke-test clinic and Krafthaus"]
```
