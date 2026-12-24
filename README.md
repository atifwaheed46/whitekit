# Whitekit

<div align="center">

<img src="./assets/whitekit-banner-light.png" alt="Whitekit - AI Pentester and Supply-Chain Security for Web Apps and APIs" width="100%">

**Whitekit is an autonomous AI pentester and supply-chain security tool for web applications and APIs.**

</div>

Whitekit analyzes application source code, checks third-party package lifecycle scripts, maps attack paths, and uses browser and command-line tooling to verify vulnerabilities with real exploitation. It produces a report only for vulnerabilities that can be proven.

This repository is the self-hosted Whitekit project: the CLI, worker, workflow engine, prompts, report renderer, Docker setup, and plugin assets.

## What Whitekit does

- Builds an architectural baseline from application source code
- Checks npm and pnpm packages for suspicious lifecycle scripts
- Maps the target's attack surface
- Runs parallel vulnerability analysis for injection, XSS, authentication, authorization, and SSRF
- Executes controlled exploitation when enabled
- Produces Markdown and PDF security reports
- Supports optional agentic static analysis
- Uses durable Temporal workflows for retries and resume
- Works with Anthropic, OpenAI, xAI, AWS Bedrock, and other Pi-compatible providers

## Safety

Whitekit actively executes exploits. Run it only against applications and environments you own or have explicit written authorization to test. Never point it at production systems without an approved testing process.

The project is intended for defensive security work. Findings require human review, and an empty report does not prove that an application is secure.

## Prerequisites

- Docker
- Node.js 22 or newer
- An AI provider API key, or a compatible Pi login
- A source-accessible target repository

## Quick start

```bash
# Configure credentials
npx whitekit setup

# Run a scan
npx whitekit start \
  -u https://your-app.example \
  -r /path/to/your-repo
```

For local development from this repository:

```bash
./whitekit build
./whitekit start -u https://your-app.example -r ./my-repo
```

The CLI creates a named workspace, starts Temporal, launches an isolated worker container, and writes reports to the workspace.

## Common commands

```bash
npx whitekit setup
npx whitekit start -u <url> -r <repo>
npx whitekit status [<workspace>]
npx whitekit logs [<workspace>]
npx whitekit scans
npx whitekit stop [<workspace>]
npx whitekit reset
```

Use `npx whitekit help` or `./whitekit help` for the full command list.

## Repository layout

- `apps/cli/` - the `whitekit` command-line interface
- `apps/worker/` - the Temporal worker, AI agents, prompts, collectors, and report pipeline
- `plugins/whitekit/` - coding-agent plugin and skill
- `docs/` - configuration, provider, safety, platform, and development guides
- `Dockerfile` and `docker-compose.yml` - worker image and Temporal infrastructure
- `whitekit` - local development entry point

## Configuration

The main configuration file is YAML. It supports:

- Authentication and login state  
- URL and source-code rules
- Exploit enable/disable
- Agentic SAST
- Report severity and confidence thresholds
- SARIF output
- Rules of engagement

See [Configuration](docs/configuration.md) and [AI providers](docs/ai-providers.md).

## Architecture

Whitekit uses:

- Docker for isolated worker execution
- Temporal for durable workflow orchestration and retries
- Pi for model runtime and agent sessions
- Playwright for browser automation
- Git checkpoints for rollback and resume
- Structured audit logs and per-agent logs

The main pipeline is:

1. Pre-recon
2. Recon
3. Vulnerability analysis
4. Exploitation
5. Reporting

See [Development](docs/development.md) and [Workspaces](docs/workspaces.md).

## Documentation

- [AI providers](docs/ai-providers.md)
- [Configuration](docs/configuration.md)
- [Development](docs/development.md)
- [Platforms](docs/platforms.md)
- [Safety](docs/safety.md)
- [Supply-chain preflight](docs/supply-chain.md)
- [Workspaces](docs/workspaces.md)
- [Coverage roadmap](docs/coverage-roadmap.md)

## License

Whitekit is licensed under the GNU Affero General Public License v3.0. See [LICENSE](LICENSE).

## Support

- [Report an issue](https://github.com/atifwaheed46/whitekit/issues)
- [View source](https://github.com/atifwaheed46/whitekit)   
