# Software review

Register the program that covers the release you want to review. Record its official rules, including scope exclusions and eligible finding categories. The administrator grants time-limited review authorization for the exact asset and version.

The software intake supports WordPress plugins, themes, and core releases, plus npm packages and other dependencies. Provide the package or plugin identifier and the release version. Use the finding record to attach relevant source files, version notes, manifests, logs, and other researcher-supplied evidence.

```mermaid
flowchart LR
    S[Software release and version] --> P[Software review intake]
    W[Website or API origin and release] --> Q[Website and API review intake]
    P --> R[Scope check and authorized evidence review]
    Q --> R
```

Start an authorized job after registering the release. The shared case workflow covers evidence review, independent verification, eligibility decisions, and report approval. See [Review and disclosure workflows](WORKFLOWS.md).
