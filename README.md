> [!NOTE]
> **Git worktrees, run limits and OpenAI cyber access checks:** scan a worktree directly, tune scans for slow model endpoints, and catch missing OpenAI access before a scan starts.

<div align="center">

<picture>
<source media="(prefers-color-scheme: dark)" srcset="./assets/github-banner-dark.png">
<source media="(prefers-color-scheme: light)" srcset="./assets/github-banner-light.png">
<img src="./assets/github-banner-light.png" alt="WhiteKit, AI Pentester for Web Apps and APIs, by Keygraph" width="100%">
</picture>

<a href="https://trendshift.io/repositories/15604" target="_blank"><picture><source media="(prefers-color-scheme: dark)" srcset="https://trendshift.io/api/badge/repositories/15604?theme=dark"><img src="https://trendshift.io/api/badge/repositories/15604" alt="KeygraphHQ%2Fwhitekit | Trendshift" style="width: 250px; height: 55px;" width="250" height="55"/></picture></a>

### WhiteKit is an autonomous, AI pentester for web applications and APIs.

It analyzes your source code, identifies attack paths, and executes real exploits to prove vulnerabilities before they reach production. **No exploit, no report.**

**This repository is WhiteKit: the full open-source agent, run locally from your command line.**

<p><strong>Launch WhiteKit</strong></p>

```bash
npx whitekit@latest
```

<sub>The interactive launcher will guide you through setup and your first pentest.</sub>

---

<a href="https://discord.gg/9ZqQPuhJB7"><picture><source media="(prefers-color-scheme: dark)" srcset="./assets/discord_button_dark.png"><source media="(prefers-color-scheme: light)" srcset="./assets/discord_button_light.png"><img src="./assets/discord_button_light.png" height="40" hspace="10" vspace="4" alt="Join Discord"></picture></a> <a href="https://keygraph.io/?utm_source=github&amp;utm_medium=referral&amp;utm_campaign=whitekit_oss_2026q4&amp;utm_content=readme_header_button"><picture><source media="(prefers-color-scheme: dark)" srcset="./assets/keygraph_button_dark.png"><source media="(prefers-color-scheme: light)" srcset="./assets/keygraph_button_light.png"><img src="./assets/keygraph_button_light.png" height="40" hspace="10" vspace="4" alt="Visit Keygraph.io"></picture></a>

---

</div>

> [!TIP]
> **AI agents and LLMs:** start with [llms.txt](llms.txt) for a concise map of this repository, or use [llms-full.txt](llms-full.txt) for the README and docs combined into one file.



## Table of Contents

- [Table of Contents](#table-of-contents)
- [What is WhiteKit?](#what-is-whitekit)
  - [Why WhiteKit Exists](#why-whitekit-exists)
  - [Why "WhiteKit"?](#why-whitekit)
  - [Not a replacement for human pentesters](#not-a-replacement-for-human-pentesters)
- [WhiteKit in Action](#whitekit-in-action)
- [Quick Start](#quick-start)
  - [Prerequisites](#prerequisites)
  - [Run WhiteKit](#run-whitekit)
- [Key Capabilities](#key-capabilities)
- [CI/CD Integrations](#cicd-integrations)
  - [GitHub Actions](#github-actions)
- [Editions](#editions)
- [Architecture](#architecture)
- [Documentation](#documentation)
- [Safety, Scope, and Limitations](#safety-scope-and-limitations)
- [License](#license)
- [Acknowledgements](#acknowledgements)
- [About Keygraph](#about-keygraph)
- [Community and Support](#community-and-support)
- [Common Questions](#common-questions)
  - [Can I self-host WhiteKit?](#can-i-self-host-whitekit)
  - [Does WhiteKit support bring your own key (BYOK)?](#does-whitekit-support-bring-your-own-key-byok)
  - [Does WhiteKit output SARIF?](#does-whitekit-output-sarif)
  - [Which AI providers does WhiteKit support?](#which-ai-providers-does-whitekit-support)
  - [Can I run WhiteKit on a local or self-hosted model?](#can-i-run-whitekit-on-a-local-or-self-hosted-model)
  - [Does WhiteKit actually exploit vulnerabilities, or just scan?](#does-whitekit-actually-exploit-vulnerabilities-or-just-scan)



## What is WhiteKit?

WhiteKit is an autonomous AI pentester developed by [Keygraph](https://keygraph.io/?utm_source=github&utm_medium=referral&utm_campaign=whitekit_oss_2026q4&utm_content=readme_intro). It performs security testing of web applications and their underlying APIs by combining source-code analysis with live exploitation.

WhiteKit analyzes your web application's source code to identify potential attack vectors, then uses browser automation and command-line tools to execute real exploits against the running application and its APIs. Only vulnerabilities with a working proof-of-concept are included in the final report.

WhiteKit is the agent. This repository is WhiteKit, the open-source pentester you run yourself. The same WhiteKit also powers Keygraph's commercial editions, [Pro and Enterprise](https://keygraph.io/pricing?utm_source=github&utm_medium=referral&utm_campaign=whitekit_oss_2026q4&utm_content=readme_intro_pricing). See [Editions](#editions) for how WhiteKit compares with Pro, Enterprise, and the Community Program.

### WhiteKit = Supply-Chain Gatekeeper + White-Box AppSec Engine (AGPL-3.0)

This repository is **WhiteKit** — a unified, CLI-first, fully autonomous AI-agentic security engine powered by the **DeepSeek API**. No custom web frontend: everything stays terminal-native plus Markdown/JSON/SARIF report files, GitHub PR comments, and Temporal's built-in workflow UI.

**Two autonomous multi-agent swarms run on the same Temporal workflow engine:**

1. **Swarm 1 — Autonomous 7-stage supply-chain gatekeeper** (`--mode supply-chain`): inspects third-party dependency changes (npm, PyPI, Go, Cargo) in pull requests, autonomously investigates each package with tool calls across 7 stages (identity/provenance, transitive trees, install scripts, obfuscation, precompiled binaries, build configs, external artifacts), and blocks malicious packages (`exit 1` + a structured PR comment) **before any build or install script executes**. Tarballs are unpacked read-only — inspected code is never run.
2. **Swarm 2 — Autonomous white-box AppSec engine** (`--mode whitebox` and `--mode full`): WhiteKit's core white-box source-code vulnerability analysis plus live DAST exploit verification against a running target (`--url`), sharing the exact same DeepSeek client and the unified reporting pipeline.

**CLI modes:**

```bash
./whitekit start --mode supply-chain -r .            # Swarm 1 only (fast PR gate; no --url needed)
./whitekit start --mode whitebox -r ./my-repo        # Swarm 2 SAST only (no live exploitation)
./whitekit start --mode full -u http://localhost:3000 -r ./my-repo
./whitekit start --mode full -u http://localhost:3000 -r . --skip-supply-chain
```

**Cost-optimized two-tier DeepSeek routing:** `deepseek-chat` (Tier 1) handles fast triage, lockfile screening and the tool-calling loops; `deepseek-reasoner` (Tier 2) is escalated automatically for deep payload deobfuscation, multi-file taint tracing, exploit verification and the final BLOCK/ALLOW merge verdicts. All verdicts parse through strict Zod schemas with retry-with-repair, and every piece of third-party text is wrapped in `<untrusted_artifact>` XML delimiters with prompt-injection sandbox rules.

**Unified reporting:** Swarm 1 + Swarm 2 findings merge into a single SARIF 2.1.0 file (`whitekit-results.sarif`, driver `WhiteKit`, rule ids `whitekit/supply-chain/stage-*` and `whitekit/<class>`), a Markdown report (`whitekit-report.md`), and — when `GITHUB_TOKEN` and `PR_NUMBER` are set — an automatic GitHub PR review comment. The starter workflow is at [.github/workflows/whitekit-ci.yml](.github/workflows/whitekit-ci.yml). Explicitly approved packages can bypass the gate via [`policies/allowlist.json`](policies/allowlist.json).

See [NOTICE](NOTICE) for the AGPL-3.0 attribution and modification summary.

<a id="why-whitekit-exists"></a>
<details>
<summary><strong>Why WhiteKit Exists</strong></summary>

Thanks to tools like Claude Code and Cursor, your team ships code non-stop. But your penetration test? That happens once a year. This creates a massive security gap. For the other 364 days, you could be unknowingly shipping vulnerabilities to production.

WhiteKit closes that gap by providing on-demand, automated penetration testing that can run against every build or release.

</details>

<a id="why-whitekit"></a>
<details>
<summary><strong>Why "WhiteKit"?</strong></summary>

It's named after Claude WhiteKit, the father of information theory. At its core, pentesting is an information problem: every probe reduces uncertainty about a system's state. The best tools maximize the signal gained from every request, turning those bits of knowledge into an exploit path.

Also, we wanted you to be able to say, "Hey Claude, run WhiteKit" to find all the security flaws in your vibe-coded app.

</details>

<a id="not-a-replacement-for-human-pentesters"></a>
<details>
<summary><strong>Not a replacement for human pentesters</strong></summary>

WhiteKit is built to work alongside expert pentesters and red teamers, not replace them. Great pentesters understand the business, chain attacks in ways nobody anticipated, and bring years of judgment that current models can't match.

WhiteKit solves a different problem: there is far more software to test than security teams have time to cover. Critical systems get periodic expert assessments, while the long tail of internal apps, APIs, and fast-moving services rarely gets tested at all.

WhiteKit shifts pentesting left into the software development lifecycle (SDLC). Use it to run exploitation-backed tests against staging environments and releases at the cadence they actually ship, and save expert human time for the risks that need someone who knows the organization.

</details>

## WhiteKit in Action

![WhiteKit running an autonomous pentest](assets/whitekit-demo.gif)

These reports are from WhiteKit OSS scans of Photoview 2.4.0, one of the applications in Doyensec's comparison of Aikido and XBOW. We ran WhiteKit against the same application version and evaluated its results separately. Read the [Doyensec study](https://doyensec.com/resources/ComparingAIApplicationSecurityTestingPlatforms_Doyensec.pdf) and our [WhiteKit follow-up comparison](docs/whitekit-xbow-aikido-benchmark.md) for the methodology, limitations, costs, and results.


| Model             | Report                                                                       | SARIF                                                            |
| ----------------- | ---------------------------------------------------------------------------- | --------------------------------------------------------------- |
| DeepSeek v4 Flash | [View report](benchmark/photoview-deepseek-v4-flash.pdf) | [SARIF](benchmark/photoview-deepseek-v4-flash.sarif) |
| Grok 4.6          | [View report](benchmark/photoview-grok-4-6.pdf)          | [SARIF](benchmark/photoview-grok-4-6.sarif)          |
| Claude Opus 5     | [View report](benchmark/photoview-opus-5.pdf)            | [SARIF](benchmark/photoview-opus-5.sarif)            |

## Quick Start



### Prerequisites

- **Docker**: required for the worker container.
- **Node.js 22+**: required for the recommended `npx` workflow.
- **AI provider credentials**: WhiteKit runs on Anthropic, OpenAI, xAI, AWS Bedrock, and [any other provider](docs/ai-providers.md#any-other-provider) in the harness catalogue — each of which you can point at a proxy or LLM gateway through a [custom base URL](docs/ai-providers.md#custom-base-url), and a model the catalogue does not carry can be described with a [custom model configuration](docs/ai-providers.md#custom-model-configuration). You bring your own key, and Keygraph never proxies your model traffic. WhiteKit is provider-agnostic. See [AI providers](docs/ai-providers.md#suggested-models) for suggested model IDs.
- **Cyber safeguards cleared with your provider**: Anthropic and OpenAI apply real-time safeguards to cyber-security workloads, which can interrupt a scan mid-run. Complete their guidance for legitimate security testers before your first run - see [AI providers](docs/ai-providers.md#cyber-safeguards-do-this-before-your-first-scan) and the [cyber verification guide](docs/ai-providers.md#cyber-safeguards-do-this-before-your-first-scan). xAI models have recently started refusing cyber-security workloads and xAI offers no verification program, so using xAI models is unsupported for now.



### Run WhiteKit

> [!WARNING]
> WhiteKit actively executes exploits. Run it only against applications and environments you own or have explicit written authorization to test. Do not run WhiteKit against production systems.

```bash
# Configure credentials with the interactive wizard.
npx whitekit@latest setup

# Run a pentest against a source-available target.
npx whitekit@latest start \
  -u https://your-app.com \
  -r /path/to/your/repo
```

WhiteKit pulls the worker image from Docker Hub, starts the required local infrastructure, mounts the target repository read-only inside an ephemeral worker container, and writes results to a local workspace.

For source builds, authenticated scans, provider-specific setup, and platform notes, see [Documentation](#documentation).

> [!TIP]
> **Prefer to use a subscription instead of API credits?**
>
> - **OpenAI Codex:** The latest version of WhiteKit supports ChatGPT Plus and Pro subscriptions. Follow the [OpenAI Codex subscription setup guide](docs/ai-providers.md#openai-codex-chatgpt-pluspro-subscription) to get started.
> - **xAI (Grok):** xAI models have recently started refusing cyber-security workloads, so xAI subscriptions are unsupported for now. See the [xAI subscription guide](docs/ai-providers.md#xai-grok-subscription) for details.
> - **Claude Code:** The latest version of WhiteKit supports Claude Pro and Max subscriptions, through a `claude setup-token` OAuth token or a Pi login. Follow the [Claude Code subscription setup guide](docs/ai-providers.md#claude-code-subscription) to get started.



## Key Capabilities

- **No exploit, no report**: Reports only vulnerabilities confirmed with a reproducible proof of concept, reducing speculative scanner noise.
- **Advanced code analysis**: Maps architecture, trust boundaries, interfaces, data flows, and critical assets before sending credible attack paths to live pentesting agents.
- **Autonomous execution**: Runs reconnaissance, analysis, exploitation, and reporting from a single command.
- **Live terminal experience**: Simplifies scan setup and shows agent progress and results without exposing orchestration logs.
- **Authenticated testing**: Supports credentials, login flows, TOTP, email authentication, focus areas, and rules of engagement through configuration.
- **OWASP-focused coverage**: Tests for exploitable injection, XSS, SSRF, broken authentication, and broken authorization.
- **Resumable workspaces**: Resumes interrupted scans without repeating completed work.
- **Native CI/CD integrations**: Runs through the official GitHub Action or GitLab CI/CD component, preserves artifacts, publishes findings, and gates releases on proven vulnerabilities.
- **Multi-format reports**: Produces evidence-rich PDF and Markdown reports plus JSON and SARIF 2.1.0. SARIF is enabled by default for exploit-mode scans.
- **Provider agnostic and BYOK**: Supports Anthropic, OpenAI, xAI, AWS Bedrock, compatible APIs and LLM gateways, and local models served through Ollama, vLLM, or LM Studio.
- **Private by design**: Runs in your infrastructure, stores results locally, and sends model requests directly to your chosen endpoint. A local endpoint keeps data inside your environment.



## CI/CD Integrations

WhiteKit can run continuously against deployed staging and development environments through official GitHub Actions and GitLab CI/CD integrations.

Both integrations:

- analyze the checked-out source repository while attacking a running target;
- preserve PDF, Markdown, and SARIF reports as pipeline artifacts;
- preserve scan and agent logs for debugging, including incomplete runs;
- support pull-request, release, and scheduled pentests;
- distinguish an incomplete assessment from a completed scan with no findings; and
- optionally fail the pipeline when WhiteKit exploits a vulnerability at or above a configured severity threshold.

A code-analysis hypothesis does not fail the pipeline. Severity gates count only findings with `status: exploited`.

### GitHub Actions

```yaml
name: WhiteKit Pentest

on:
  workflow_dispatch:

permissions:
  security-events: write

jobs:
  pentest:
    runs-on: ubuntu-latest

    steps:
      - uses: actions/checkout@v4

      - name: Run WhiteKit
        uses: your-org/whitekit-action@v1
        with:
          url: https://staging.example.com
          api-key: ${{ secrets.WHITEKIT_AI_API_KEY }}
          fail-on-severity: high
          upload-sarif: true
```

The Action defaults `repo` to the checked-out GitHub workspace. It uploads one artifact containing the security assessment reports and SARIF, plus a separate run artifact containing scan and agent logs. Enabling `upload-sarif` publishes supported findings to GitHub code scanning.

Requirements:

- a private repository;
- a runner with Docker and Docker Compose v2;
- access to the running staging or development target; and
- a model-provider credential stored as a GitHub Actions secret.

Use your organization's WhiteKit GitHub Action repository and replace `your-org/whitekit-action@v1` with its published action reference.

## Editions

| Edition | What it is | Price |
| --- | --- | --- |
| **WhiteKit** (open source) | This repository. A complete autonomous pentester you run yourself, locally or in CI/CD, against an application whose source code you have. Well suited to individual developers and small teams. | Open source under AGPL-3.0. You pay only your own model costs. |
| **Community Program** | Keygraph Pro at no cost, for U.S.-based 501(c)(3) nonprofits and for seed or pre-Series-A startups with 20 or fewer active developers. | $0 in cloud service fees while you qualify. |
| **Pro** | Keygraph's cloud-hosted edition, managed by Keygraph, with every module included. | $50 per active developer per month. |
| **Enterprise** | Everything in Pro, self-hosted in your own environment or fully air-gapped. | Custom. |

See [keygraph.io/pricing](https://keygraph.io/pricing?utm_source=github&utm_medium=referral&utm_campaign=whitekit_oss_2026q4&utm_content=readme_editions_pricing) for current prices and the full feature table.

**Pro**, **Enterprise**, and the **Community Program** are powered by an enhanced, enterprise-grade version of the WhiteKit engine, and all three add:

- **Black-box pentesting**: tests the running application from the outside, with no source code needed.
- **Dependency (SCA) and secret checks**: SCA with reachability, and secrets scanning that includes repository history.
- **Findings management**: one record per vulnerability per repository across scans and scanners, with status history, owners, SLAs, and dashboards.
- **Fix pull requests and retests**: reviewable fix pull requests, with each fix verified by re-analysis and exploit replay, without a full rescan.
- **Jira and access control**: two-way Jira sync, SSO, RBAC, and audit logs.

No source code? Use the [Blackbox Pentester](https://keygraph.io/agentic-blackbox-pentester?utm_source=github&utm_medium=referral&utm_campaign=whitekit_oss_2026q4&utm_content=readme_editions_blackbox).

[Compare WhiteKit, Pro, and Enterprise in detail →](docs/keygraph-platform.md)

## Architecture

WhiteKit combines multi-stage security code analysis with live reconnaissance and exploitation:

```mermaid
flowchart TD
    S["Source code"] --> EXISTING["Recon + vulnerability analysis"]
    S --> SAST["Agentic security code analysis"]

    EXISTING -- "Pentest candidates" --> REC["Finding reconciliation<br/>(merge + deduplicate)"]
    SAST -- "SAST candidates" --> REC

    REC -- "Reconciled exploitation queue" --> EXP["Exploitation agents"]
    APP["Running application"] --> EXP

    EXP -- "Exploit demonstrated" --> REPORT["Reporting<br/>PDF · Markdown · SARIF"]
    EXP -- "No exploit demonstrated" --> DROP["Discard"]

    REPORT --> CICD["CI/CD gate"]
```



Stage by stage:

1. **Recon and vulnerability analysis** explores the running application, ties runtime behavior back to the source, and runs specialized agents across Injection, XSS, SSRF, Authentication, and Authorization.
2. **Agentic security code analysis** maps the application's architecture, trust boundaries, exposed interfaces, dependencies, data flows, and high-risk assets, then opens targeted investigations against them.
3. **Finding reconciliation** merges both streams of candidates, deduplicates the overlap, and groups what remains into an exploitation queue.
4. **Exploitation agents** attempt real proof-of-concept attacks against the running application.
5. **Validation** throws out every candidate WhiteKit can't demonstrate.
6. **Reporting** produces PDF and Markdown reports with the evidence attached, plus structured JSON and SARIF for downstream systems.

Only live-validated vulnerabilities become WhiteKit pentest findings or count toward CI/CD severity gates.

Each scan runs in an ephemeral Docker container with an isolated workspace and per-invocation orchestration.

## Documentation

Use these guides for operational detail:


| Guide                                                     | Use it for                                                                                                                                                                |
| --------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| [Source build and CLI commands](docs/development.md)      | Cloning, building, common commands, output paths, and local development.                                                                                                  |
| [Configuration](docs/configuration.md)                    | Authenticated testing, login flows, rules of engagement, and report filters.                                                                                              |
| [AI providers](docs/ai-providers.md)                      | Selecting the model, the supported providers (Anthropic, OpenAI, xAI, AWS Bedrock, and any other Pi-supported provider), and custom LLM gateways.                             |
| [Platforms and networking](docs/platforms.md)             | Windows/WSL2, Linux, macOS, Docker networking, local apps, and custom hostnames.                                                                                          |
| [Workspaces and resuming](docs/workspaces.md)             | Naming workspaces, resuming interrupted scans, and workspace storage.                                                                                                     |
| [Safety and limitations](docs/safety.md)                  | Authorized-use requirements, non-production guidance, mutative effects, cost, and model caveats.                                                                          |
| [Coverage and roadmap](docs/coverage-roadmap.md)          | Current vulnerability coverage and planned work.                                                                                                                          |
| [Pro and Enterprise](docs/keygraph-platform.md)           | WhiteKit compared with Pro, Enterprise, and the Community Program: black-box pentesting, SCA and secrets, findings management, fix pull requests, retests, Jira, and deployment. |




## Safety, Scope, and Limitations

WhiteKit is not a passive scanner. Its exploitation agents can create users, submit forms, mutate application state, trigger outbound requests, and otherwise affect the target system. Use sandboxed, staging, or local development environments with disposable data.

You are responsible for using WhiteKit legally and ethically. Do not point WhiteKit at systems, repositories, or applications you do not own or do not have explicit authorization to test.

Important limitations:

- WhiteKit is tuned for fast, code-informed pentesting in everyday development and CI/CD. Exhaustive agentic SAST, broader scanner coverage, centralized governance, and full-lifecycle vulnerability management are delivered through Pro, Enterprise, and the Community Program.
- Findings still require human review. LLM-generated reports can contain weakly supported or incorrect details.
- Anthropic, OpenAI, xAI, and AWS Bedrock are built-in providers, and any other provider in the harness catalogue works too — each reachable through a custom base URL that points it at a proxy or LLM gateway. Model capability varies, and a model that does not follow WhiteKit's instructions or tool-use constraints reliably will produce weaker results.
- A full run can take roughly 1 to 1.5 hours and may incur LLM API costs depending on model pricing and application complexity.
- Do not scan untrusted or adversarial codebases. AI-powered tools that read source code can be exposed to prompt injection.

Read the full [Safety and limitations](docs/safety.md) guide before running WhiteKit in a new environment.

## License

WhiteKit is licensed under the [GNU Affero General Public License v3.0](LICENSE).

Commercial and enterprise licensing is available for organizations that need different license terms, commercial support, private redistribution, managed-service use, or broader deployment options, including Keygraph Pro and Enterprise.

For commercial licensing, contact [whitekit@keygraph.io](mailto:whitekit@keygraph.io).

## Acknowledgements

Thanks to [Pi](https://github.com/earendil-works/pi),
[Playwright CLI](https://github.com/microsoft/playwright-cli),
and [Mantis](https://github.com/google/mantis).

See [THIRD_PARTY_NOTICES.md](./THIRD_PARTY_NOTICES.md) for licensing and attribution details.

## About Keygraph

**Keygraph** is the company behind WhiteKit. It also builds **Keygraph Pro** and **Keygraph Enterprise**, the commercial editions that close the full AppSec lifecycle and run an enhanced build of WhiteKit as their pentesting engine.

## Community and Support

**Community office hours** are available for hands-on help with bugs, deployments, and configuration questions.

- US/EU: Thursday, 10:00 AM PT
- Asia: Thursday, 2:00 PM IST
- [Book a slot](https://cal.com/george-flores-keygraph/whitekit-community-office-hours)

[Join Discord](https://discord.gg/cmctpMBXwE) to ask questions, share feedback, and connect with other WhiteKit users.

At this time, Keygraph is not accepting external code contributions. Issues are welcome for bug reports and feature requests:

- Report bugs through your organization's WhiteKit issue tracker.
- Suggest features through your organization's WhiteKit discussions.

Stay connected:

- [Keygraph website](https://keygraph.io/?utm_source=github&utm_medium=referral&utm_campaign=whitekit_oss_2026q4&utm_content=readme_community_website)
- [Twitter/X: @KeygraphHQ](https://twitter.com/KeygraphHQ)
- [LinkedIn: Keygraph](https://linkedin.com/company/keygraph)



## Common Questions



### Can I self-host WhiteKit?

Yes. WhiteKit runs inside your infrastructure in an ephemeral worker container. It mounts the repository read-only and writes results to a local workspace.

Keygraph never receives your source code and never proxies your model traffic. Your model requests go straight to the provider or endpoint you configure, and they carry source and application context with them. Point WhiteKit at a locally hosted endpoint and that traffic stays inside your environment too.

### Does WhiteKit support bring your own key (BYOK)?

Yes, always. You provide the LLM credentials WhiteKit uses to run a pentest, in every deployment, open source and commercial. WhiteKit sends model requests straight to the provider or endpoint you configure, and Keygraph never proxies them. In self-hosted Enterprise deployments, model requests never touch Keygraph's infrastructure: they leave your environment only to reach the endpoint you configure. In Keygraph Pro, which Keygraph hosts, model requests are routed through Keygraph's LLM gateway.

### Does WhiteKit output SARIF?

Yes. WhiteKit emits SARIF 2.1.0, the OASIS standard format for static analysis results, alongside structured JSON. Any SARIF consumer reads it: code scanning services, vulnerability management platforms, security dashboards, and CI/CD pipelines. It is written by default on exploit-mode scans; set `report.sarif` to `"false"` in your configuration file to opt out.

### Which AI providers does WhiteKit support?

Anthropic, OpenAI, xAI, and AWS Bedrock are built in and configured directly by provider ID. Beyond those, WhiteKit runs on any provider in the Pi harness catalogue, named the same `<provider>:<model-id>` way. Any provider can be pointed at a proxy or LLM gateway through a custom base URL, which overrides only the endpoint and keeps that provider's API dialect. A model the catalogue does not carry, such as one a router or gateway serves under its own ID, or a self-hosted model, is described in a [custom model configuration](docs/ai-providers.md#custom-model-configuration) file and passed with `--models-config`. WhiteKit uses a single unified model setting throughout a pentest.

### Can I run WhiteKit on a local or self-hosted model?

WhiteKit works with local models served through Ollama, vLLM, or LM Studio, which expose an OpenAI-compatible endpoint, as well as routers such as OpenRouter and LLM gateways such as LiteLLM. A model the harness catalogue does not carry, which most self-hosted models are, is described in a [custom model configuration](docs/ai-providers.md#custom-model-configuration) file passed with `--models-config`; routers and gateways can also be reached with a custom base URL. Capability varies, and a model that does not follow WhiteKit's instructions or tool-use constraints reliably will produce weaker pentests than a frontier model, so take this path only if you know how your chosen model behaves. See [Local and self-hosted models](docs/ai-providers.md#local-and-self-hosted-models).

### Does WhiteKit actually exploit vulnerabilities, or just scan?

WhiteKit executes real exploits. It reports a finding only when it has produced a working proof-of-concept, and discards hypotheses it cannot prove. It is a pentester, not a passive scanner.

**Built by [Keygraph](https://keygraph.io/?utm_source=github&utm_medium=referral&utm_campaign=whitekit_oss_2026q4&utm_content=readme_footer)**
