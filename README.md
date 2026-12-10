# Whitekit

**Whitekit is a self-hosted workspace for reviewing WordPress releases, software packages, and website files, then preparing and tracking responsible disclosures.**

![WordPress and package records and website files moving through an evidence review into a disclosure report](documentation/assets/whitekit-overview.webp)

[Quick start](#quick-start) · [Supported assets](#supported-assets) · [Review workflow](#review-workflow) · [Documentation](#documentation)

## Supported assets

| Asset | What you register | What you can attach to a finding |
| --- | --- | --- |
| **WordPress** | A plugin, theme, or core release and its exact version | Source files, release notes, screenshots, and logs |
| **Packages and dependencies** | An npm package or dependency identifier and version | Manifests, lockfiles, release files, and analyst notes |
| **Websites and APIs** | A web origin and a release label | Website files, redacted exports, screenshots, and observations |

Each program has its own rules, scope, and eligibility criteria. Whitekit checks the recorded rules and the asset's authorization as cases progress. Files are researcher-supplied evidence attached to a finding. Observations from testing performed by the researcher can be recorded and reviewed alongside those files.

## Review workflow

```mermaid
flowchart TD
    A["Program rules and exact asset version"] --> B["Time-limited review authorization"]
    B --> C["Start review job and create finding"]
    C --> D["Attach encrypted evidence"]
    D --> E["Record validation observations"]
    E --> F["Independent verification"]
    F --> G["False-positive, duplicate, severity, and eligibility review"]
    G --> H["Draft and approve a report revision"]
    H --> I["Export report for manual submission"]
    I --> J["Record program response and any payment"]
```

- **Set scope for each job.** Record official rule revisions, exclusions, and eligibility, then grant access for a specific asset and release. A workspace emergency stop pauses active review jobs.
- **Build an evidence trail.** Encrypt attachments at rest, check file integrity on download, and record review decisions with their supporting evidence and reviewer identity.
- **Review findings independently.** A different reviewer records an independent decision. Keep false-positive and duplicate assessments, severity rationale, and rule-based eligibility in the case history.
- **Prepare a disclosure.** Review and approve a specific report revision and export it as Markdown, HTML, or PDF. Submit it through the program's own channel, then log its reference, status, and any received bounty.
- **Track work across cases.** Use the dashboard for pending reviews, audit history, research notes, and recorded outcomes. Optional Telegram status notices and budgeted AI checklists are available. Checklist requests send stage and record counts, while reviewers make the case decisions.

## Quick start

Clone the repository and open the project folder in your editor.

```sh
git clone https://github.com/atifwaheed46/whitekit.git
cd whitekit
```

For a local walkthrough, follow [SQLite setup](documentation/SETUP.md#local-development-with-sqlite) with Python 3.12 and Node.js 24. Seed the synthetic demo in a separate database, open **http://localhost:3000**, and select **Open demo workspace**.

For a shared workspace, follow [PostgreSQL and Docker Compose setup](documentation/SETUP.md#postgresql-and-docker-compose). Create an administrator account and a reviewer account for a different person. Review the [security and privacy model](SECURITY.md) before adding real case data.

## Documentation

| Guide | What it covers |
| --- | --- |
| [Software review](documentation/SOFTWARE_ENGINE.md) · [Website and API review](documentation/WEB_ENGINE.md) | Asset registration, scope, and evidence |
| [Review and disclosure workflows](documentation/WORKFLOWS.md) | Lifecycle, independent verification, and report approval |
| [Architecture](ARCHITECTURE.md) · [Database](documentation/DATABASE.md) · [API](documentation/API.md) | Application components and data model |
| [Deployment](documentation/DEPLOYMENT.md) · [Advisory review roles](documentation/AGENT_REGISTRY.md) | Maintenance, notifications, and optional model budgets |
| [Testing](documentation/TESTING.md) · [Roadmap](ROADMAP.md) | Verification and current release scope |
