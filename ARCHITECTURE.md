# Architecture

A single FastAPI application owns database writes. React uses the same origin and a cookie-backed session. The software intake accepts researcher-entered release metadata. The web intake accepts researcher-entered origins and release labels. Both feed the same evidence and disclosure workflow. Neither adapter fetches targets.

```mermaid
flowchart LR
    R[Researcher] --> UI[Private console]
    UI --> API[Authenticated API]
    API --> P[Scope and workflow policy]
    P --> S[Software intake]
    P --> W[Web intake]
    S --> F[Finding lifecycle]
    W --> F
    F --> D[(PostgreSQL)]
    F --> E[(Encrypted evidence)]
    F --> O[Notification outbox]
    O --> T[Telegram]
    F --> X[Approved draft export]
```

## Implementation order

1. Define relational schemas, migrations, authentication, scope decisions, and audit attribution.
2. Build separate intake adapters with scope-bound review jobs and the finding lifecycle.
3. Bind encrypted evidence and documented review decisions to revisioned report snapshots.
4. Add manual disclosure, reward tracking, notification delivery, and the dashboard.
5. Exercise the end-to-end workflow and document deployment and operational limits.
