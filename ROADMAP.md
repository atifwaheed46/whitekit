# Roadmap and delivery status

Implemented in this release

- PostgreSQL-backed case management and Alembic migrations, with SQLite for local development.
- Patchstack-first software and secondary web evidence intake, plus asset-level authorization and review job control.
- Encrypted evidence, independent reviewer checks, disclosure drafts, exports, manual submission and payment history, and research notes.
- React dashboard, audit trail, and optional Telegram and advisory model adapters.
- Docker Compose deployment configuration and database-backed maintenance and notification worker.

Release limits

- The evidence workflow records human observations. There is no automated target discovery, target interaction, exploitation, reproduction, or local lab runner.
- Rules and eligibility are researcher-entered. Advisories and duplicate checks are recorded from reviewer-selected sources. Program-specific reports use stored reporting requirements within a common disclosure structure.
- Review roles assess checklist readiness from workflow metadata. They receive no evidence or source code. OpenAI and Anthropic adapters require credentials, a compatible model, and configured pricing. A local provider adapter is unavailable.
- Operational metrics are based on persisted records. Acceptance history and reviewer activity are visible, but long-term benchmark scoring and comparative agent quality analytics are outside this release.
- Docker Compose files are provided. See the testing guide for the deployment paths actually verified.
