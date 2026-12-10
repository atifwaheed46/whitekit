# Research Console

Research Console is a private workspace for Patchstack-focused evidence review and responsible disclosure. Separate software-release and web-origin intake adapters feed a shared, authenticated case workflow.

Register a program, record its current official rules, and grant time-limited authorization for one exact asset and version. Reviewers can then register cases, attach encrypted evidence, document validation performed by the researcher, record an independent review, and prepare an approval-gated disclosure. Markdown, HTML, and PDF exports are available for private review. Record program updates and received payments after manual submission.

## Run the application

Follow [Setup](documentation/SETUP.md) to start PostgreSQL and the application with Docker Compose, create administrator and reviewer accounts, and configure a demo on a separate database. Read [Workflows](documentation/WORKFLOWS.md) for the case lifecycle and [Security](SECURITY.md) for the deployment boundary.

The two intake adapters store identifiers and evidence supplied by researchers. Validation actions record approvals and observations. Model roles are opt-in checklist advisors that receive workflow stage and counts. The service has no scanner, target browser, exploit generator, validation runner, vulnerable lab, or report submission client.

| Area | Documentation |
| --- | --- |
| System architecture | [Architecture](ARCHITECTURE.md) and [roadmap](ROADMAP.md) |
| Installation and operations | [Setup](documentation/SETUP.md), [deployment](documentation/DEPLOYMENT.md), and [security](SECURITY.md) |
| Data and API | [Database](documentation/DATABASE.md) and [API](documentation/API.md) |
| Workflow and review roles | [Workflows](documentation/WORKFLOWS.md) and [agent registry](documentation/AGENT_REGISTRY.md) |
| Intake engines | [Patchstack software](documentation/PATCHSTACK_ENGINE.md) and [web intake](documentation/WEB_ENGINE.md) |
| Verification | [Testing](documentation/TESTING.md) and [changelog](CHANGELOG.md) |
