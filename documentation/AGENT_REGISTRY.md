# Advisory review roles

The registry stores 25 logical roles across software, web, and shared review. Each revision has an engine, allowable stages, model, enabled state, daily cost budget, timeout, and audit history. The stage-specific checklist instructions and enum result contract are defined in `backend/app/agents.py` and `backend/app/schemas.py`.

```mermaid
flowchart LR
    H[Human requests checklist] --> A[Role and scope checks]
    A --> B[Reserve request and token budget]
    B --> C[Provider receives stage and counts]
    C --> V[Validate advisory response]
    V --> R[Record for human review]
    H --> W[Human workflow decision]
    W --> P[Deterministic policy]
```

The provider receives an application-controlled stage name and counts of evidence and review records. The result is one of four readiness labels. The role registry assigns no tools. Independent verification, severity, program eligibility, and report approval remain attributed human decisions.

Configure `AI_PROVIDER` as `openai` or `anthropic`, `AI_API_KEY`, and a single deployment-approved `AI_MODEL`. The role must use that model name and have a positive administrator-configured budget. Define all daily, monthly, job, and engine budgets in USD millionths. Provider pricing uses USD millionths per million tokens. A reservation charges the maximum configured token estimate before the request. Successful responses reconcile to provider-reported input and output counts. Unconfirmed requests retain their reservation because provider billing cannot be established. Job, engine, and role cost caps reset daily.
