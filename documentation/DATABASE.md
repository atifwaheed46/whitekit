# Database

PostgreSQL is the deployment database. Alembic creates the schema and the singleton emergency-stop controller. SQLite with foreign keys enabled supports development and tests. Database timestamps are stored in UTC and serialized with a UTC offset.

```mermaid
erDiagram
    USERS ||--o{ SESSIONS : signs_in
    PROGRAMS ||--o{ RULES : revisions
    PROGRAMS ||--o{ ASSETS : contains
    RULES ||--o{ AUTHORIZATIONS : governs
    ASSETS ||--o{ AUTHORIZATIONS : scopes
    AUTHORIZATIONS ||--o{ JOBS : permits
    JOBS ||--o{ FINDINGS : contains
    FINDINGS ||--o{ EVIDENCE : references
    EVIDENCE ||--|| EVIDENCE_BLOBS : encrypts
    FINDINGS ||--o{ REVIEWS : assessed_by
    FINDINGS ||--o{ REPORTS : revisions
    FINDINGS ||--o| SUBMISSIONS : disclosed_as
    SUBMISSIONS ||--o{ SUBMISSION_EVENTS : records
    SUBMISSIONS ||--o{ PAYMENTS : receives
    AGENTS ||--o{ AGENT_RUNS : executes
    FINDINGS ||--o{ AGENT_RUNS : advises
    FINDINGS ||--o{ MEMORY : informs
```

Review rows store stage, decision, rationale, supporting evidence IDs and stage-specific details. Evidence, report revisions, submission events, audit events, and payments are attributed. Payment amounts are stored in ISO currency minor units and aggregated by currency. Provider costs are stored in USD millionths.

PostgreSQL takes a transactional control row lock before state-changing review actions. SQLite serializes writers with an immediate transaction. Record and audit updates commit in the same transaction. Alembic migrations provide rollback definitions for local recovery drills. Create and test a backup before rolling back a deployed database.
