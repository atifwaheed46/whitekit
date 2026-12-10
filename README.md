# WhiteKit V2

WhiteKit is a personal, local-first workspace for authorized WordPress and npm research and responsible disclosure. It helps you track exact releases, assess observations, preserve evidence, and prepare reports for manual submission to Patchstack.

| Task | WhiteKit command |
| --- | --- |
| Record a dated rule snapshot and attest to the exact release scope | `whitekit scope` |
| Register an authorized local ZIP or source directory | `whitekit import` |
| Inventory files, record reviewed source, import JSON or SARIF observations | `whitekit review` |
| Record a candidate, evidence, and review decisions | `whitekit findings`, `whitekit evidence` |
| Confirm observed impact and approve a report revision | `whitekit validate`, `whitekit report` |
| Track submission outcomes, received rewards, and model costs | `whitekit findings outcome`, `whitekit history`, `whitekit costs` |
| Test status notifications or back up your records | `whitekit notify test`, `whitekit backup` |

## Quick start

```sh
git clone --branch whitekit-v2 https://github.com/atifwaheed46/whitekit.git
cd whitekit
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install .
whitekit setup
whitekit doctor
```

The default workspace uses SQLite with local AES-GCM encryption for source files and evidence. Default setup requires zero API keys and incurs zero API spend. Optional AI reviews assess approved, redacted analyst notes. Human validation and submission remain separate actions.

```mermaid
flowchart LR
  R["Current rules and exact version"] --> A["Authorization"]
  A --> S["Local ZIP or source tree"]
  S --> F["Candidate and evidence"]
  F --> H{"Human confirms observed impact"}
  H -->|More evidence needed| F
  H -->|Impact documented| D["Draft and approve Markdown report"]
  D --> M["Researcher submits manually"]
  M --> O["Record outcome and received reward"]
```

Start with the [synthetic walkthrough](WORKFLOW.md). If you used V1, follow [backup and migration](SETUP.md#preserve-v1-records) before changing your deployment.

[Setup](SETUP.md) · [Configuration](CONFIGURATION.md) · [AI providers](AI_PROVIDERS.md) · [Patchstack](PATCHSTACK.md) · [Architecture](ARCHITECTURE.md) · [Security](SECURITY.md) · [Testing](TESTING.md) · [Troubleshooting](TROUBLESHOOTING.md)
