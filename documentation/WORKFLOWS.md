# Review and disclosure workflows

An administrator attests to an official rules revision and grants time-limited review permission for an exact asset and release. Start a review job and record candidate findings against it. Resuming a job or advancing a case rechecks authorization. Emergency stop pauses active jobs and requires a separate resume action after clearing it.

```mermaid
flowchart TD
    A[Exact asset and release] --> R{Latest rules verified and current?}
    R -- Yes --> S{Asset allowed and authorization active?}
    S -- Yes --> E{Emergency stop clear?}
    E -- Yes --> J[Allow workflow action]
    R -- No --> D[Block action]
    S -- No --> D
    E -- No --> D
```

```mermaid
flowchart LR
    C[Candidate] --> E[Evidence pending and review]
    E --> V[Approval to record validation]
    V --> I[Independent verification]
    I --> F[False-positive and duplicate review]
    F --> S[Severity and eligibility]
    S --> R[Draft and report quality]
    R --> H[Human approval]
    H --> M[Manual submission record]
    M --> O[Program outcome and payment]
    O --> Z[Closed]
    E --> X[Insufficient evidence]
    V --> Y[Validation failed]
    I --> N[Invalid or needs review]
```

The validation stage records researcher-supplied observations and linked evidence. Independent verification requires a person other than the case creator and the person who recorded validation. Duplicate assessments require a documented source. Severity may be undetermined. An asserted severity requires a CWE, CVSS version, prerequisites, and written uncertainty.

```mermaid
sequenceDiagram
    participant R as Researcher
    participant A as API
    participant D as Case database
    R->>A: Create disclosure draft
    A->>D: Freeze current report revision
    R->>A: Record quality review
    R->>A: Approve revision explicitly
    A->>D: Record actor and approval
    R->>A: Enter manually obtained submission reference
    A->>D: Store submission and audit event
```

The approval step attaches to one report revision. Drafts may be exported with a draft label. Approval is required before entering the submission record. A payment is recorded separately and is required before marking a reward paid.

After rules change or an authorization expires, an administrator can grant a new authorization for the same exact asset and renew it on the existing job. Cases in the report stages return to eligibility review when the rule revision changes. The original case, evidence, and report history remain available.
