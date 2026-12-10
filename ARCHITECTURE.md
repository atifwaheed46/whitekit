# Architecture

The CLI is the single entry point. SQLite holds authorization, artifact inventories, evidence indexes, findings, review events, report revisions, usage reservations, and queued notifications. AES-GCM encrypts artifact contents, evidence, validation notes, rule snapshots, and report snapshots. Each encrypted record binds its identifier via associated data and records a SHA-256 checksum.

```mermaid
flowchart LR
  U["Researcher"] --> C["Python CLI"]
  C --> G["Current-rule and exact-release gate"]
  G --> W["Artifact and case services"]
  W --> D[("SQLite and encrypted blobs")]
  G --> B["Bounded review and usage ledger"]
  B --> P["Optional configured provider"]
  P --> B
  B --> D
  C --> H["Human approval"]
  H --> M["Markdown or JSON export"]
  D --> N["Explicit notification delivery"]
```

A single review invocation evaluates researcher-selected notes for a given role. Explicit invocation, rechecked authorization, transactional reservations, a bounded result schema, and an iteration limit govern the exchange. The source inventory is deterministic. Scope, validation, quality, and report-readiness roles produce evidence critiques. The disclosure renderer reads immutable human-supplied facts. SQLite write transactions protect updates and budget reservations from concurrent CLI calls.

V1 source and migrations remain available in their Git revision. V2 uses its own database and encrypted backup format.
