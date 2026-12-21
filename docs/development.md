# Source Build and CLI Commands

This guide covers the source-build workflow, common CLI commands, repository paths, and output locations. For the fastest first run, use the `npx` workflow in the main README.

## Prerequisites

- Docker
- Node.js 22+
- pnpm
- AI provider credentials

## Clone and Build

Use the source-build workflow if you want to run Whitekit from a local clone, modify the open-source CLI, or keep the worker image built locally.

```bash
# 1. Clone Whitekit.
git clone https://github.com/atifwaheed46/whitekit.git
cd whitekit

# 2. Configure credentials.
cp .env.example .env

# 3. Install dependencies and build.
pnpm install
pnpm build

# 4. Run a pentest.
./whitekit start -u https://your-app.com -r /path/to/your-repo
```

At minimum, your `.env` file should include one supported AI provider credential, such as:

```bash
ANTHROPIC_API_KEY=your-api-key
```

Environment variables can also be exported directly:

```bash
export ANTHROPIC_API_KEY="your-api-key"
```

## Prepare Your Repository

Whitekit can scan any repository on your machine. Pass an absolute or relative path with `-r`.

```bash
npx whitekit start -u https://example.com -r /path/to/repo
./whitekit start -u https://example.com -r ./relative/path
```

The target repository is mounted read-only inside the worker container.

## Common Commands

Monitor progress:

```bash
npx whitekit logs [<workspace>]     # defaults to the single running scan, else the most recent
npx whitekit status [<workspace>]   # same default target; add --json for a machine-readable snapshot
npx whitekit scans
npx whitekit version
```

With no workspace, `logs` and `status` follow the single running scan; when several are running, name one.

Source-build equivalents:

```bash
./whitekit logs [<workspace>]                 # the combined live log (unchanged default)
./whitekit logs [<workspace>] --agent <name>  # tail one agent's own log
./whitekit logs [<workspace>] --list-agents   # list the agents with their own log
./whitekit status [<workspace>]
./whitekit scans
./whitekit version
```

Every scan writes one combined `.whitekit/workflow.log` and a per-agent projection of it under
`.whitekit/agents/`: one file per pipeline agent (`recon.log`, `xss-vuln.log`, …) and one per Capella
stage (`agentic-sast-research.log`, …). Delegated subagents fold into their parent's file, and a
Capella stage's concurrent sessions share its file with an inline session label. The combined log
stays canonical; the per-agent files are best-effort projections.

Open the Temporal Web UI for detailed monitoring:

```bash
open http://localhost:8233
```

Stop Whitekit:

```bash
npx whitekit stop [<workspace>] # stop one scan (defaults to the single running scan; confirms first; add --yes/-y to skip)
npx whitekit stop --all         # stop all scans (Temporal stays up)
npx whitekit reset              # stop everything and wipe all Temporal data (type 'confirm' to proceed; cannot be skipped)
```

Source-build equivalents:

```bash
./whitekit stop [<workspace>]             # stop one scan (defaults to the single running scan; confirms first; add --yes/-y to skip)
./whitekit stop --all                     # stop all scans (Temporal stays up)
./whitekit reset                          # stop everything and wipe all Temporal data (type 'confirm' to proceed; cannot be skipped)
```

Usage examples:

```bash
# Basic pentest.
npx whitekit start -u https://example.com -r /path/to/repo

# With a configuration file.
npx whitekit start -u https://example.com -r /path/to/repo -c /path/to/my-config.yaml

# Custom output directory.
npx whitekit start -u https://example.com -r /path/to/repo -o ./my-reports

# Named workspace.
npx whitekit start -u https://example.com -r /path/to/repo -w q1-audit

# Stream the log until the scan finishes, then exit on its outcome (useful in CI).
npx whitekit start -u https://example.com -r /path/to/repo --follow

# Validate the configured login only, then stop (no pentest or report).
npx whitekit start -u https://example.com -r /path/to/repo -c /path/to/my-config.yaml --validate-auth

# List running and completed scans.
npx whitekit scans
```

Source-build examples:

```bash
./whitekit start -u https://example.com -r /path/to/repo
./whitekit start -u https://example.com -r /path/to/repo -c /path/to/my-config.yaml
./whitekit start -u https://example.com -r /path/to/repo -o ./my-reports
./whitekit start -u https://example.com -r /path/to/repo -w q1-audit
./whitekit start -u https://example.com -r /path/to/repo --follow
./whitekit start -u https://example.com -r /path/to/repo -c /path/to/my-config.yaml --validate-auth
./whitekit scans

# Rebuild the worker image.
./whitekit build --no-cache
```

## Output and Results

Results are saved to the workspaces directory:

- `./workspaces/` in source-build mode
- `~/.whitekit/workspaces/` in `npx` mode

Use `-o <path>` to copy deliverables to a custom output directory after a run completes.

Output structure — the run directory's top level holds the final report, in PDF and Markdown; everything else is nested under a hidden `.whitekit/` directory:

```text
workspaces/{hostname}_{sessionId}/
|-- Security-Assessment-Report.pdf  # the final report (PDF)
|-- Security-Assessment-Report.md   # the final report (Markdown)
`-- .whitekit/                       # internals
    |-- deliverables/               # report source, per-phase analysis, queues
    |-- agents/                     # per-agent log projections, one file per agent/Capella stage
    |-- prompts/                    # rendered prompts
    |-- scratchpad/                 # screenshots, scripts
    |-- session.json                # resume state
    `-- workflow.log
```
